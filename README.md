# AlphaLens

<p align="center">
  <strong>Evidence-first financial event research RAG workbench</strong>
</p>

<p align="center">
  <img alt="CI" src="https://github.com/ZaneZheng0/alphalens/actions/workflows/ci.yml/badge.svg" />
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white" />
  <img alt="React 19" src="https://img.shields.io/badge/React-19-149ECA?logo=react&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Pydantic-009688?logo=fastapi&logoColor=white" />
  <img alt="Docker Compose" src="https://img.shields.io/badge/Deployment-Docker_Compose-2496ED?logo=docker&logoColor=white" />
</p>

<p align="center">
  <img alt="AlphaLens research workbench" src="docs/assets/alphalens-research-workbench.png" />
</p>

<details>
  <summary>390px mobile workspace</summary>
  <p align="center">
    <img alt="AlphaLens mobile research workbench" src="docs/assets/alphalens-mobile-workbench.png" width="390" />
  </p>
</details>

AlphaLens 是一个基于公开上市公司 Filing 与冻结行情证据的事件研究 RAG
工作台。它关注的不是“上传 PDF 后聊天”，而是一个更接近真实 AI 产品的完整
链路：

```text
公开来源与不可变身份
→ DocumentIR 与结构感知 Parent-Child
→ BM25 + Qwen Dense + 应用层 RRF
→ As-Of / 字段级更正
→ 有限 Agent + 只读行情 SQL + 确定性计算
→ 结构化答案与服务端 Citation
→ PDF.js / 时间线 / 行情图 / Eval / Operations
```

项目定位是“可运行、可评测、可解释的金融事件研究 RAG 原型”，不是投资
建议、真实交易系统或生产级研究平台。

## Current status

Final local-delivery audit completed on **2026-08-08**. The bilingual product
clarity pass was completed and verified on **2026-08-09**.

| Milestone | Capability | Status |
|---|---|---|
| M0–M18 | 数据/RAG、时序、单 Agent、结构化答案、PDF Citation、Durable Worker、SQL 行情与图表 | Accepted |
| M19 | TransUnion 字段级更正、As-Of、冲突拒绝、双 PDF | Bounded accepted |
| M20 | Text-first 选择性多模态、图表/表格 Cell 验证和失败降级 | Bounded accepted |
| M21 | 123 文档、31 事件链、35 行情计算、200 Case、最终 Qwen Index | Accepted |
| M22 | Unified Eval、消融、Bad Case、性能/恢复/安全 | Accepted local gate; retrieval latency gap disclosed |
| M23 | Document Operations、最终文档、空卷/浏览器/契约验收 | Accepted local final-delivery gate |
| M24 | 双语工作区、问题优先入口、渐进式研究条件与移动端验收 | Accepted UI gate |

`production_approved=false`。真实 Answer LLM 与真实 VLM 均未通过最终门禁，
不会把 deterministic acceptance adapter 描述成真实模型能力。M11 的正式结论
仍是 `NO_RERANKER_PASSED`，产品检索链保留 RRF。

Final evidence snapshot:

| Evidence | Result |
|---|---:|
| Final Retrieval | 159 Evidence-bearing Cases; overall RRF Recall@10 `0.952830` |
| Eligible final-test Retrieval | 15 Cases; RRF Recall@10 `0.966667` |
| Unified Eval | `190 / 200` PASS; 10 retained Bad Cases |
| Recovery / Security | `7 / 7` probes; `14 / 14` fixed security Cases |
| M23 Operations / Browser | 6 typed actions; 14 route/viewport observations |
| Production / SLA | `false` / `false` |

已知的 `final_temporal_version_final_test_001` 仍只有 Recall@10 `0.5`；本机
Hybrid Retrieval P95 为 `4255.665 ms`，高于 PRD 初始 `800 ms` 开发目标。
这些差距保留在报告中，不会被总体通过率掩盖。

## What the project demonstrates

### Reproducible data foundation

- official SEC Inline XBRL HTML or accepted official PDF source bytes;
- Manifest, allowlisted host, size and SHA-256 validation;
- deterministic viewer PDF projection with an independent identity;
- pinned PyMuPDF DocumentIR and normalized page/BBox coordinates;
- structure-aware Parent/Child ChunkSet with complete source traceability;
- immutable local/MinIO artifacts and versioned configuration fingerprints.

### Retrieval that can be explained

- Elasticsearch SmartCN BM25 and selected-Qwen Dense lanes;
- application-layer RRF with per-hit contribution provenance;
- company, document type, report period, publication, As-Of, current/prior and
  future-exclusion hard filters;
- Child ranking followed by bounded Parent/neighbor ContextPack expansion;
- frozen BGE/Qwen Cross-Encoder ablations; no reranker enabled without a
  non-regression gate.

### A/B/D growth paths

- **A — Correction-aware Temporal RAG:** immutable original/amendment/later
  documents, field-level `CORRECTS`/`SUPPLEMENTS`, effective-value resolver,
  no-silent-merge conflict refusal and synchronized old/new PDF Evidence.
- **B — Bounded Agentic RAG:** one explicit state machine with four Typed
  Tools, PostgreSQL durable Task/Job/Event/Attempt state, cancellation, rerun,
  failed-step retry, lease recovery and replayable SSE.
- **D — Selective multimodal Evidence:** text-first route, one target page/one
  visual-call maximum, immutable chart/table Artifacts, exact Cell validation
  and a fallback that withholds unverified numbers.

### Frontend as a product layer

- structured QueryBundle controls instead of display-only filters;
- Task state rail, public Tool timeline, retry/lineage and Trace ID;
- server-authoritative ECharts price/cumulative/excess series;
- PDF.js Citation deep links, page navigation and normalized BBox overlay;
- correction timeline and dual-document comparison;
- Eval control room with split/category/ablation/Bad Case/security/performance;
- protected 123-document Operations console and artifact identity ledger;
- desktop-first responsive layout with a dedicated 390px acceptance path.

## Final data boundary

The frozen M21 scope is:

| Dimension | Value |
|---|---:|
| Companies | 11 |
| Industries | 3 |
| Immutable documents | 123 |
| Event/correction chains | 31 |
| Parent units | 21,160 |
| Child units | 58,269 |
| Frozen market calculations | 35 |
| Gold Cases | 200 |
| Smoke Cases | 20 |
| Sealed final holdback | 20 |

Splits are isolated by company and event chain:

```text
development: 5 companies / 60 documents / 120 Cases
held-out:    3 companies / 36 documents / 40 Cases
final-test:  2 companies / 24 documents / 20 sealed Cases
adversarial: 1 company  / 3 documents  / 20 Cases
```

Final-test IDs do not enter Smoke, model selection, ablations, thresholds, or
prompt/retrieval tuning.

## Architecture

```mermaid
flowchart LR
    UI["React / TypeScript Workbench"] -->|"REST + SSE"| API["FastAPI modular monolith"]
    API --> PG[("PostgreSQL")]
    API --> ES[("Elasticsearch")]
    API --> OBJ[("MinIO / immutable local artifacts")]
    WK["Independent Python Worker"] -->|"lease / heartbeat / events"| PG
    WK --> ES
    WK --> OBJ
    CLI["Explicit typed operations CLI"] --> PG
    CLI --> ES
```

The deployment unit is Docker Compose. The architecture intentionally does not
include GraphRAG, multi-Agent orchestration, arbitrary code/network tools,
microservices, Kubernetes, or an event-bus cluster.

Detailed diagrams and sequences:

- [System architecture](docs/architecture/AlphaLens-system-architecture.md)
- [Architecture decisions](docs/adr/)

## Core runtime flow

1. Web submits natural-language query plus structured filters.
2. API atomically creates a durable Task, initial Event, and leased Job.
3. Worker resolves route and As-Of scope before retrieval/model loading.
4. SmartCN BM25 and Qwen Dense retrieve independently; application RRF fuses.
5. Parent/neighbor Context Compiler builds a bounded Evidence ContextPack.
6. Agent optionally calls document, artifact, read-only market, and calculation
   tools under a four-call limit.
7. Answer Provider outputs only structured sections, Claims, and allowlisted
   Evidence IDs.
8. Citation, Numeric, and Temporal Validators fail closed.
9. Server maps IDs to immutable document/calculation locators and emits one
   atomic `answer.completed` Event.
10. Browser replays ordered SSE state and renders answer, Evidence, PDF, chart,
    timeline, Debug, Eval, and operations views.

No unvalidated token stream is shown as a final answer, and the model cannot
author a URL, page number, BBox, quote, calculation record, SQL fragment, or
operation command.

## Technology stack

| Area | Stack |
|---|---|
| Web | React 19, TypeScript, Vite, React Router, TanStack Query, Zustand, PDF.js, ECharts |
| API | Python 3.13, FastAPI, Pydantic, SQLAlchemy/Alembic |
| Worker | independent Python process, leased PostgreSQL Jobs |
| Retrieval | Elasticsearch 8.19 + SmartCN + cosine dense vector/HNSW |
| Embedding | pinned Qwen3-Embedding-0.6B QInt8 ONNX CPU |
| Data | PostgreSQL, MinIO/local immutable artifacts |
| Repository | pnpm workspace + uv workspace |
| Deployment | Docker Compose |
| Contracts | OpenAPI → generated TypeScript declarations |

## Repository map

```text
apps/web                              React/Vite product UI
services/api                          FastAPI modular monolith
services/worker                       independent leased Worker and fixed operation executor
packages/python/alphalens-core        shared document/domain contracts
packages/python/alphalens-eval        immutable Eval/report contracts
packages/typescript/api-client        OpenAPI and generated TypeScript
configs                               versioned parser/chunk/model/retrieval policies
data/manifests                        public-source manifests
data/corpora                          corpus and index identity reports
data/eval                             Gold Dataset and immutable Eval reports
docs/adr                              architecture decisions
docs/architecture                     system and sequence diagrams
docs/delivery                         setup/demo/design review/acceptance material
docs/eval                             human-readable milestone acceptance
scripts                               build, acceptance and validation entry points
infra                                 Docker and PostgreSQL migrations
```

## Quick start

Requirements: Node.js 24+, pnpm 11+, Python 3.13, uv, Docker Desktop/Compose.

```powershell
pnpm install --frozen-lockfile
uv sync --frozen --all-packages
Copy-Item .env.example .env
docker compose up -d --build migrate api worker web
docker compose ps
```

Local surfaces:

- Web: `http://127.0.0.1:4173`
- API readiness: `http://127.0.0.1:8000/api/v1/health/ready`
- API docs: `http://127.0.0.1:8000/api/v1/docs`

The Admin password and session signing key belong only in ignored `.env` data.
See [Setup and troubleshooting](docs/delivery/SETUP-AND-TROUBLESHOOTING.md) for
the final corpus build, recovery, and clean-volume procedure.

## Accepted evidence and read-only validation

The sealed Final Holdback already executed exactly once on 2026-08-08 from Git
`d5f423e5d3a75a1eaeefc4cf30983a01329dab6a`. **Do not run the Final writer
again.** Accepted execution identities are preserved in the reports:

| Stage | Identity |
|---|---|
| Corpus | `e435e075862434961b18221f52dd873faf1e9158e839cd561e293d3d0178ea5f` |
| Dataset | `61c392d7b16d585ae9c162967cc20abcccc127bde312f1747c682933d5133a16` |
| Retrieval Config | `bb5989d00f7fef24ce3ee976b4825b90f6efe550eba748eaf9a40f05bbd52e92` |
| Unified Run | `2d6a176920b3fdd5461fb4fa1cc4eab4565c178cfb05146d3c134f849e0f55ca` |
| M23 Operations | `8d68b31a8737caacc700fd92ff7160060736ce6a135b6696999c90ad7c691a02` |

Use only read-only validation for the accepted release:

```powershell
uv run python scripts/validate_m21_final_foundation.py
uv run python scripts/validate_m22_final_retrieval.py
uv run python scripts/build_m22_unified_eval.py
uv run python scripts/run_m22_performance_acceptance.py
uv run python scripts/run_m22_security_acceptance.py
uv run python scripts/validate_m22_unified_acceptance.py
uv run python scripts/write_m23_browser_acceptance.py
uv run python scripts/validate_m23_final_delivery.py
```

Source acquisition, index rebuilds, and report writers remain explicit developer
operations for a **new versioned experiment**. They are not part of read-only
verification of this accepted evidence chain.

## Document operations boundary

The protected `/operations` page may create only:

```text
VERIFY_PIPELINE
REPARSE
RECHUNK
REEMBED
REINDEX
DELETE
```

- Verify performs bounded API-side hash/identity checks.
- Four rebuild actions create a PostgreSQL record and require an explicit local
  invocation of `scripts/run_m23_document_operation.py --operation-id ...`.
- Extra command/path/SQL/Python/URL/model fields are rejected with 422.
- Final-corpus `DELETE` is recorded as
  `BLOCKED / immutable_corpus_delete_denied` and removes nothing.

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
docker compose config --quiet
```

The accepted final release evidence includes:

- passing M21, M22 Retrieval, M22 Unified, and M23 Validators;
- OpenAPI and TypeScript double-generation byte stability;
- isolated empty-volume Compose migration/start/restart acceptance;
- all seven final routes at desktop and 390px with no page-level overflow or
  console errors;
- 22 frontend test files / 79 tests and 407 Python tests passing;
- ESLint, TypeScript, Vite Build, Ruff, Pyright and Compose Config passing;
- a requirement-by-requirement PRD audit and clean publication worktree.

The production build retains a non-blocking large-chunk warning, and Pytest
retains one third-party Starlette TestClient deprecation warning. They are known
maintenance items, not hidden gate failures.

## Project documentation

- [Five-minute demo and video plan](docs/delivery/DEMO-SCRIPT-AND-VIDEO-PLAN.md)
- [Verified project highlights](docs/delivery/VERIFIED-PROJECT-HIGHLIGHTS.md)
- [Technical design Q&A](docs/delivery/TECHNICAL-DESIGN-QA.md)
- [Capability and non-claim ledger](docs/delivery/CAPABILITY-AND-NON-CLAIM-LEDGER.md)
- [Final FR/AC/NFR acceptance matrix](docs/delivery/FINAL-ACCEPTANCE-MATRIX.md)
- [Implementation status](docs/STATUS.md)
- [Product and technical PRD](docs/product/AlphaLens-PRD.md)

## Honest boundaries

- public-data prototype; no investment advice or trading action;
- deterministic/offline Answer Provider; no real Answer LLM quality claim;
- deterministic visual acceptance adapter; no real VLM quality claim;
- committed market snapshots; no live-feed claim;
- local single-node performance evidence; Hybrid Retrieval P95 misses the initial target; no production SLA;
- local signed Admin session; no enterprise IAM;
- no arbitrary SQL, Python, shell, browser, filesystem, or network tool;
- at-least-once Job execution with idempotency; no exactly-once claim;
- generated Dataset expansion is source-verified but not entirely manually
  labelled;
- projected viewer PDFs are not official SEC PDFs;
- no claim that RAG eliminates hallucinations or automates complete financial
  research.
