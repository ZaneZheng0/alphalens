# AlphaLens capability and non-claim ledger

This is the authoritative technical review-facing scope ledger after the accepted M23
local final-delivery gate on 2026-08-08. A capability may be described only with
the exact boundary and evidence in this file. Execution reports preserve their
historical Git identities; the current publication commit must not relabel them.

Canonical release evidence:

- Corpus `e435e075862434961b18221f52dd873faf1e9158e839cd561e293d3d0178ea5f`;
- Final Retrieval Run `80c3e59fd2c727c2643d193bf6590196aa1ecf7fb8da83a42d661746a1a234ea`;
- Unified Run `2d6a176920b3fdd5461fb4fa1cc4eab4565c178cfb05146d3c134f849e0f55ca`;
- M23 Operations fingerprint `8d68b31a8737caacc700fd92ff7160060736ce6a135b6696999c90ad7c691a02`;
- M23 Browser report `beb5bcfebbafaa0922dd7057a6fb27dcfd41a149e6723f608f6267f2a2ca0bd1`.

## Capability status vocabulary

| Label | Meaning |
|---|---|
| Accepted | code, tests, immutable artifact, runtime probe, and relevant browser path passed |
| Bounded accepted | accepted only for the documented corpus/provider/deployment boundary |
| Measured with known gap | evidence exists, but an aspirational target is not met and must stay disclosed |
| Disabled | contract or adapter may exist, but it is not in the accepted product path |
| Not implemented | explicitly outside project scope |

## Data and retrieval capabilities

| Capability | Accepted status | Scope and evidence | Safe technical review wording |
|---|---|---|---|
| Public Filing acquisition | Bounded accepted | official SEC HTML/PDF bytes, allowlisted hosts, Manifest and SHA-256; M2/M7/M19/M21 validators | “对冻结公开来源做可重现摄入” |
| Final corpus scale | Accepted | 11 companies, 3 industries, 123 documents, 31 chains; M21 Validator | “最终公开语料达到 PRD 范围” |
| SEC HTML viewer projection | Bounded accepted | deterministic PyMuPDF PDF projection with independent identity | “生成查看/解析产物，不冒充官方 PDF” |
| DocumentIR | Bounded accepted | page/block/table/BBox and parser identity | “解析层与 Chunk/Citation 解耦” |
| Parent-Child chunking | Accepted | structural Children for ranking, Parents/neighbors for context | “细粒度召回、结构上下文恢复” |
| Qwen embedding | Bounded accepted | pinned Qwen3-Embedding-0.6B, QInt8 ONNX CPU, 1024 dimensions, final Manifest | “冻结模型与运行时，不宣称通用最优” |
| BM25 | Accepted | SmartCN lane, metadata hard filter, timings and rankings | “独立可回放 lexical lane” |
| Dense retrieval | Accepted | selected-Qwen vectors and immutable Alias | “独立 dense lane” |
| Application RRF | Accepted | rank contributions and frozen configuration | “融合逻辑在应用层可观测” |
| Cross-Encoder reranker | Disabled/rejected | BGE and Qwen candidates evaluated; no candidate passed gate | “评测后选择不上线” |
| Parent/neighbor ContextPack | Accepted | deduplication, grouping, coverage and token budget | “受限上下文编译，不是直接拼 Top-K” |

## Temporal, Agent, and answer capabilities

| Capability | Accepted status | Scope and evidence | Safe technical review wording |
|---|---|---|---|
| As-Of retrieval | Accepted | availability resolved before retrieval; future exclusion | “先冻结当时可见文档，再检索” |
| Filing progression | Bounded accepted | typed, evidence-backed `PROGRESSES`; not blanket supersession | “文档序列表达，不滥用失效语义” |
| Field-level correction | Bounded accepted | TransUnion original/amendment/supplement chain | “支持经过审计的字段级更正切片” |
| Conflict refusal | Accepted | no-silent-merge status and Evidence | “冲突时显式拒答” |
| Single bounded Agent | Accepted | one state machine, four maximum typed calls | “有限 Agent，不是多 Agent 自由规划” |
| Document search tool | Accepted | bounded corpus/filter and stable Evidence output | “Typed Tool” |
| Artifact inspection tool | Accepted | immutable page/source Artifact IDs | “只读证据检查” |
| Market SQL tool | Bounded accepted | allowlisted parameterized query, read-only role | “模型文本不能变 SQL” |
| Event return calculation | Bounded accepted | deterministic sessions/formula/missing policy | “服务端计算，不让模型口算” |
| Durable execution | Accepted | PostgreSQL Task/Job/Event/lease/attempt | “独立 Worker + at-least-once + 幂等” |
| Cancellation/retry/recovery | Accepted | queued/running cancel, rerun, failed-step retry, stale lease | “失败路径可演示” |
| Structured ResearchAnswer | Bounded accepted | deterministic offline Answer Provider and stable schema | “验证完整回答协议，不宣称真实 LLM 质量” |
| Real Answer LLM | Disabled | final report must say `answer_model_executed=false` | “Adapter 预留，未通过最终门禁” |
| Claim-Level Citation | Accepted | allowlisted ID, server source resolver, PDF/calculation Citation | “模型不能编造 URL/页码/BBox” |
| Numeric/Temporal/Citation validation | Accepted | fail-closed validators and typed failure codes | “验证后一次性返回答案” |

## Frontend capabilities

| Capability | Accepted status | Scope and evidence | Safe technical review wording |
|---|---|---|---|
| Research controls | Accepted | company, As-Of, date range, event, document, benchmark, window | “控件真实进入 QueryBundle” |
| Replayable SSE UI | Accepted | snapshot + ordered events + duplicate/gap handling | “刷新/断线后恢复，不只做 loading 动画” |
| Task lineage and operations | Accepted | root/parent/retry/attempt/Trace | “任务生命周期可审计” |
| ECharts market view | Accepted | server-authoritative price/cumulative/excess series | “浏览器展示，不重算权威值” |
| PDF.js Citation navigation | Accepted | deep link, page, Quote, normalized BBox, zoom | “Claim 到原文区域” |
| Correction comparison | Bounded accepted | synchronized old/new PDF and field redline | “版本关系可视化” |
| Selective multimodal Evidence | Bounded accepted | one reviewed Apple chart/table page plus failure path | “text-first，一页一次，数字回落 Cell” |
| Real VLM | Disabled | deterministic offline adapter only | “没有真实 VLM 质量声明” |
| Eval control room | Accepted | protected run identity, split/category, seven ablations, Bad Case, latency and security | “指标可复现，不是静态假数据” |
| Document operations | Bounded accepted | local Admin inventory, pipeline ledger, six typed actions/history; M23 report | “运维控制面不是 Shell” |
| Desktop and 390px | Bounded accepted | 7 routes × 2 viewports, zero page overflow/errors, API connected | “引用 14 条最终浏览器记录，不宣称完整跨浏览器矩阵” |

## Evaluation, security, and delivery capabilities

| Capability | Accepted status | Scope and evidence | Safe technical review wording |
|---|---|---|---|
| Stable Evidence Dataset | Accepted | 200 Cases, six categories, four company/event-chain-isolated splits | “Evidence ID 不依赖可变 Chunk ID” |
| Sealed final holdback | Accepted | 20 sealed IDs, 15 eligible retrieval Cases, no Smoke/tuning overlap, executed once | “阈值冻结后只执行过一次，不能重跑” |
| Ablations | Accepted | retrieval, reranker, context, chunking, embedding, answer and visual routing | “一次只改变一个主要变量” |
| Bad Case notes | Bounded accepted | protected PostgreSQL note/status/row-version round-trip | “人工分析不改冻结标签” |
| Local performance report | Measured with known gap | seven P50/P95 operations; Hybrid Retrieval P95 `4255.665 ms` exceeds initial `800 ms` target | “本机证据，明确说检索延迟目标未达，不是 SLA” |
| Recovery probes | Accepted | 7/7 admission, cancellation, lease, restart, SSE and Alias probes | “运行态故障路径有探针” |
| Local Guest/Admin | Bounded accepted | signed HttpOnly cookie, expiry, Guest denial and CSRF | “本地保护层，不是企业 IAM” |
| Security suite | Bounded accepted | 14/14 prompt/tool/path/Citation/HTML/log/request/rate Cases | “覆盖已定义边界，不宣称生产安全认证” |
| Document operation CLI | Bounded accepted | fixed enum dispatch, idempotent history, no stored command evaluation | “显式开发者操作，不是工作流平台” |
| OpenAPI stability | Accepted | two byte-identical exports and generated TypeScript; recorded SHA-256 | “前后端契约可重复生成” |
| Empty-volume Compose | Bounded accepted | isolated project/volumes, migration `EXITED_0`, health and API/Worker restart persistence | “本地一键冷启动验收，不是生产部署” |

## Final measured facts for technical review use

- final-test RRF Recall@10: `0.966667` across 15 eligible retrieval Cases;
- overall Final RRF Recall@10: `0.952830`; zero RRF Zero-Hit Cases;
- Unified Eval: `190 / 200` PASS with 10 retained Bad Cases;
- known final temporal Bad Case: Recall@10 `0.5`;
- all 7 recovery probes and all 14 security Cases passed;
- external billed model cost: `$0.00`;
- local Hybrid Retrieval P95: `4255.665 ms`, above the initial target;
- `production_approved=false`, `production_sla_claimed=false`, real Answer LLM
  disabled, real VLM disabled, reranker disabled.

## Explicit non-claims

| Non-claim | Why |
|---|---|
| Investment advice or trading system | outputs are public-data research evidence and may be incomplete |
| Internal company project | AlphaLens is an independently built public-data prototype |
| Production high concurrency | only local bounded concurrency is measured |
| Production SLA | local P50/P95 cannot establish a cloud SLA |
| Enterprise IAM | local signed Admin session is intentionally limited |
| Distributed rate limiting | limiter is single-node/in-memory |
| Live market feed | accepted calculations use committed immutable snapshots |
| Fully automatic financial research | routes and tools are intentionally bounded |
| Arbitrary web research | runtime Agent network access is disabled |
| Arbitrary SQL/code/shell/browser/path tool | no such tool exists; extra fields are rejected |
| Real Answer LLM quality | deterministic offline provider is used for final contract acceptance |
| Real VLM quality | deterministic visual adapter proves contract/fallback only |
| Reranker improvement | no evaluated reranker passed the frozen gate |
| GraphRAG | typed relations are used; no graph-generation pipeline exists |
| Multi-Agent architecture | one bounded Agent state machine exists |
| Microservices/Kubernetes | modular monolith, independent Worker, Docker Compose |
| Exactly-once execution | runtime uses at-least-once with idempotency |
| Perfect hallucination prevention | validators reduce bounded failures; unknown cases remain possible |
| Manual review of every generated Case | source identities are verified; not every generated label is manually audited |
| Official SEC PDF for projected documents | official HTML is source truth; PDF is a labelled viewer artifact |

## Release checklist for claims

Before publishing a project summary, README, or demo:

1. run the M21, M22, and M23 read-only Validators against the submitted publication commit;
2. copy only exact metrics from canonical reports;
3. include split, sample count, provider/model identity, and limitation;
4. ensure `productionApproved`, real Answer Model, and real VLM flags remain
   consistent everywhere;
5. search the repository for unsupported “production”, “real-time”, “GraphRAG”,
   “multi-agent”, “SLA”, and percentage-improvement claims;
6. keep failure, fallback, and rejected-candidate paths in the demo.

