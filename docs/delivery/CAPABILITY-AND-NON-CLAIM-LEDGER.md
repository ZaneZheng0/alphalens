# AlphaLens capability and non-claim ledger

This is the authoritative technical review-facing scope ledger. A capability may be
described as implemented only when its evidence column passes on the submitted
commit. The current milestone status remains in `docs/STATUS.md`.

## Capability status vocabulary

| Label | Meaning |
|---|---|
| Accepted | code, tests, immutable artifact, runtime probe, and relevant browser path passed |
| Bounded accepted | accepted only for the documented corpus/provider/deployment boundary |
| Built, pending final gate | implementation exists but final runtime evidence is incomplete |
| Disabled | contract or adapter may exist, but it is not in the accepted product path |
| Not implemented | explicitly outside project scope |

## Data and retrieval capabilities

| Capability | Intended final status | Scope and evidence | Safe technical review wording |
|---|---|---|---|
| Public Filing acquisition | Bounded accepted | official SEC HTML/PDF bytes, allowlisted hosts, Manifest and SHA-256; M2/M7/M19/M21 validators | “对冻结公开来源做可重现摄入” |
| Final corpus scale | Accepted only after M21 | 11 companies, 3 industries, 123 documents, 31 chains | “最终公开语料达到 PRD 范围” |
| SEC HTML viewer projection | Bounded accepted | deterministic PyMuPDF PDF projection with independent identity | “生成查看/解析产物，不冒充官方 PDF” |
| DocumentIR | Bounded accepted | page/block/table/BBox and parser identity | “解析层与 Chunk/Citation 解耦” |
| Parent-Child chunking | Accepted | structural Children for ranking, Parents/neighbors for context | “细粒度召回、结构上下文恢复” |
| Qwen embedding | Bounded accepted after M21 | pinned Qwen3-Embedding-0.6B, QInt8 ONNX CPU, 1024 dimensions | “冻结模型与运行时，不宣称通用最优” |
| BM25 | Accepted | SmartCN lane, metadata hard filter, timings and rankings | “独立可回放 lexical lane” |
| Dense retrieval | Accepted | selected-Qwen vectors and immutable Alias | “独立 dense lane” |
| Application RRF | Accepted | rank contributions and frozen configuration | “融合逻辑在应用层可观测” |
| Cross-Encoder reranker | Disabled/rejected | BGE and Qwen candidates evaluated; no candidate passed gate | “评测后选择不上线” |
| Parent/neighbor ContextPack | Accepted | deduplication, grouping, coverage and token budget | “受限上下文编译，不是直接拼 Top-K” |

## Temporal, Agent, and answer capabilities

| Capability | Intended final status | Scope and evidence | Safe technical review wording |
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

| Capability | Intended final status | Scope and evidence | Safe technical review wording |
|---|---|---|---|
| Research controls | Accepted | company, As-Of, date range, event, document, benchmark, window | “控件真实进入 QueryBundle” |
| Replayable SSE UI | Accepted | snapshot + ordered events + duplicate/gap handling | “刷新/断线后恢复，不只做 loading 动画” |
| Task lineage and operations | Accepted | root/parent/retry/attempt/Trace | “任务生命周期可审计” |
| ECharts market view | Accepted | server-authoritative price/cumulative/excess series | “浏览器展示，不重算权威值” |
| PDF.js Citation navigation | Accepted | deep link, page, Quote, normalized BBox, zoom | “Claim 到原文区域” |
| Correction comparison | Bounded accepted | synchronized old/new PDF and field redline | “版本关系可视化” |
| Selective multimodal Evidence | Bounded accepted | one reviewed Apple chart/table page plus failure path | “text-first，一页一次，数字回落 Cell” |
| Real VLM | Disabled | deterministic offline adapter only | “没有真实 VLM 质量声明” |
| Eval control room | Accepted only after M22 | run identity, split/category, ablation, Bad Case, latency, security | “指标可复现，不是静态假数据” |
| Document operations | Accepted only after M23 | Admin inventory, pipeline ledger, typed actions/history | “运维控制面不是 Shell” |
| Desktop and 390px | Accepted only after final browser audit | no page overflow and no console errors | “仅引用最终浏览器记录” |

## Evaluation, security, and delivery capabilities

| Capability | Intended final status | Scope and evidence | Safe technical review wording |
|---|---|---|---|
| Stable Evidence Dataset | Accepted after M21 | 200 Cases, six categories, four isolated splits | “Evidence ID 不依赖可变 Chunk ID” |
| Sealed final holdback | Accepted after one M22 execution | 20 final Cases, no Smoke/tuning overlap | “只在阈值冻结后执行一次” |
| Ablations | Accepted after M22 | retrieval, reranker, context, chunking, embedding, answer, visual routing | “一次只改变一个主要变量” |
| Bad Case notes | Bounded accepted after M22 | PostgreSQL note/status/row version | “人工分析不改冻结标签” |
| Local performance report | Bounded accepted after M22 | P50/P95, sample count, machine/method identity | “本机证据，不是 SLA” |
| Recovery probes | Accepted after M22 | admission, cancellation, lease, restart, SSE, Alias | “运行态故障路径有探针” |
| Local Guest/Admin | Bounded accepted after M22 | signed HttpOnly cookie, expiry, CSRF | “本地保护层，不是企业 IAM” |
| Security suite | Bounded accepted after M22 | prompt/tool/path/Citation/HTML/log/request/rate cases | “覆盖已定义边界，不宣称生产安全认证” |
| Document operation CLI | Bounded accepted after M23 | fixed enum dispatch, idempotent history | “显式开发者操作，不是工作流平台” |
| OpenAPI stability | Accepted after M23 | two byte-identical exports and generated TypeScript | “前后端契约可重复生成” |
| Empty-volume Compose | Accepted only after final isolated run | separate project/volumes, migrations, health, restart/recovery | “本地一键冷启动验收” |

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

1. run M21, M22, and M23 Validators on the submitted commit;
2. copy only exact metrics from canonical reports;
3. include split, sample count, provider/model identity, and limitation;
4. ensure `productionApproved`, real Answer Model, and real VLM flags remain
   consistent everywhere;
5. search the repository for unsupported “production”, “real-time”, “GraphRAG”,
   “multi-agent”, “SLA”, and percentage-improvement claims;
6. keep failure, fallback, and rejected-candidate paths in the demo.

