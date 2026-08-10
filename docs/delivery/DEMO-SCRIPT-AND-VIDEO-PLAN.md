# AlphaLens five-minute demo and video plan

## Demo objective

In five minutes, prove that AlphaLens is more than a PDF chat wrapper:

1. a research question becomes a durable, bounded Task;
2. document retrieval, version scope, market calculation, and Citations share
   one auditable Trace;
3. field-level corrections and selective visual Evidence fail closed;
4. Eval and operations expose engineering decisions and honest boundaries.

Use accepted pre-created Tasks for the main recording. A live Task may be run
afterward, but the core video should not depend on model download, cold ONNX
load, public network access, or nondeterministic timing.

## Primary five-minute script

### 0:00–0:35 — Product problem

Open `/research`.

Say:

> 上市公司事件研究不是“搜到一段文本”就结束。研究员需要知道某个时间点能看到哪份财报、后续是否更正、公告后交易日收益如何计算，以及每条结论能否回到原文。AlphaLens 把这些步骤放进一个可运行、可评测、可追踪的工作台。

Point to:

- Company, As-Of, document type, benchmark, and event-window controls;
- the four-call safety boundary;
- API connection state and Trace-oriented product language.

### 0:35–1:25 — Durable Agent task

Use the accepted question:

> 截至 2025-05-02，Apple 回购披露后二十个交易日相对 SPY 的超额收益是多少？

Open the pre-created completed Task rather than waiting for a fresh run.

Say:

> 前端提交的不只是字符串，而是 QueryBundle。API 原子创建 Task 和 Job，独立 Worker 通过租约执行四个 Typed Tools。这里展示的是公开状态、参数摘要、耗时和重试，不展示隐藏思维链。

Show:

- operation, root/parent/retry lineage;
- state rail from queued to completed;
- `search_documents`, `inspect_document_artifact`, `query_market_data`, and
  `calculate_event_return`;
- durable SSE event tape and retry count.

### 1:25–2:10 — Deterministic answer and market evidence

Scroll to the validated result.

Say:

> 收益率不是让模型口算。服务端按冻结交易日序列和只读 SQL 数据计算，再由 Numeric 和 Temporal Validator 核对。当前接受样例中，AAPL 为 -1.65%，SPY 为 4.58%，超额收益为 -6.23%。这些数字是该冻结样例的结果，不是投资建议。

Show:

- structured `ANSWER_COMPLETED` status;
- company return, benchmark return, excess return, and exact window;
- server-authoritative ECharts series, formula, baseline, and missing-session
  policy;
- one Citation jump to PDF.js and the normalized BBox.

### 2:10–2:55 — Correction-aware Temporal RAG

Open `/corrections` with the TransUnion accepted Case.

Question:

> 截至 2024-02-01，TransUnion Q3 2023 商誉减值的有效值是多少？

Say:

> 更正不是覆盖整份文档。AlphaLens 先按 As-Of 冻结可见 Filing，再沿字段级 CORRECTS 和 SUPPLEMENTS 关系解析有效值。原始披露为 495 million dollars，修订后采用 414 million dollars；未被更正的字段继续来自原文。

Show:

- original, amendment, and later confirmation timeline;
- later document excluded at the selected As-Of;
- reported/corrected/adopted value cards;
- synchronized old/new PDF Evidence;
- `NO SILENT MERGE` and Answer Model disabled labels.

### 2:55–3:35 — Selective multimodal Evidence

Open `/multimodal` with the Apple stock-performance chart Case.

Say:

> 我没有对整份 PDF 做全量视觉推理。系统先走文本路径，只有图表确实增加证据时，才渲染一个目标页面和区域。最终每个数字还必须落回同页表格 Cell；验证失败就只保留文本和 PDF，不输出未经验证的数值。

Show:

- text-first routing reason;
- one-page/one-call budget;
- chart, source table, exact Cell mapping, Artifact identity, and BBox;
- `REAL VLM OFF` and explicit fallback status.

### 3:35–4:20 — Retrieval and Eval control room

Open `/eval` as local Admin.

Say:

> 最终语料是 123 份不可变文档、31 条事件链和 200 个 Case。开发、held-out、adversarial 与 sealed final 分开。这里可以比较 BM25、Dense、RRF、被拒绝的 Reranker、Child-only 和 Parent 扩展，并检查每个 Bad Case 的期望/实际 Evidence。

Show:

- run identity, Git SHA, corpus/Dataset/index fingerprints;
- split and category rails;
- Retrieval/Context/Reranker ablations;
- one Bad Case and PostgreSQL note;
- performance P50/P95 scope and security ledger;
- production approval false.

Do not quote a quality or latency number unless the final committed report is
open on screen.

### 4:20–4:50 — Document operations

Open `/operations`.

Say:

> 运维页不是一个 Shell 控制台。浏览器只能创建六种枚举动作。Verify 由 API 做 Hash 校验；重解析、重切分、重向量和重建索引必须显式运行固定 CLI。任何额外 command、path、SQL 或 URL 字段都会 422，最终语料删除会被记录为 BLOCKED。

Show:

- 123-document inventory and filters;
- source → viewer → IR → chunk → embedding → index ledger;
- typed buttons and CLI-required explanation;
- operation history and blocked delete record.

### 4:50–5:00 — Close with scope

Say:

> 这个项目证明的是公开数据上的完整 RAG 工程：可重现数据链、时序版本、有限 Agent、确定性计算、选择性多模态、Claim-Level Citation 和领域 Eval。它不是交易系统，也不宣称企业 IAM、生产 SLA、真实 VLM 或完全自动研究。

## Video shot plan

| Shot | Duration | Screen | Interaction | Narration focus |
|---|---:|---|---|---|
| 1 | 0:00–0:15 | Research hero | slow pointer sweep | product problem |
| 2 | 0:15–0:35 | structured controls | change 20D/benchmark, then restore | QueryBundle is real state |
| 3 | 0:35–1:05 | completed Task top | highlight lineage and state rail | durable API/Worker boundary |
| 4 | 1:05–1:25 | tool cards + event tape | scroll only | typed tools, no hidden reasoning |
| 5 | 1:25–1:55 | answer metrics + chart | switch excess/cumulative tab | deterministic market result |
| 6 | 1:55–2:10 | Citation viewer | click accepted Citation | server-owned page/BBox |
| 7 | 2:10–2:55 | correction timeline | switch As-Of / selected field | field-level correction |
| 8 | 2:55–3:35 | visual Evidence | reveal chart/table/Cell | text-first visual gate |
| 9 | 3:35–4:20 | Eval | filter split and open one Bad Case | reproducible metrics and ablations |
| 10 | 4:20–4:50 | Operations | select document and action drawer | typed local operations |
| 11 | 4:50–5:00 | capability boundary | no interaction | honest close |

## Recording checklist

- use a clean browser profile or hide unrelated tabs;
- record at 1920×1080 or 1440×900 with 100% browser zoom;
- pre-warm API, Worker, Elasticsearch, and the selected retrieval path;
- verify all pages show `API 已连接` before recording;
- use existing accepted Tasks so the video is deterministic;
- keep Admin password, cookies, `.env`, terminal history, local file paths, and
  private browser data out of frame;
- disable notifications;
- keep the browser console closed unless demonstrating zero errors;
- capture one separate 390px mobile shot for the final engineering appendix;
- record voice and screen separately if retakes are likely;
- add subtitles for English identifiers and Chinese explanation;
- do not edit screenshots to fabricate READY, PASS, metrics, or model status.

## Backup path if a live dependency fails

| Failure | Backup |
|---|---|
| fresh Task is slow | open the accepted completed Task |
| ONNX cold start | use frozen Debug replay and explain lazy load |
| Elasticsearch unavailable | show immutable report and failure UX; do not claim live retrieval |
| PDF Range issue | open the cached accepted viewer PDF and Artifact ledger |
| Admin session expired | re-login off-camera; never expose password |
| chart resize issue | reload at the accepted desktop viewport |
| visual adapter unavailable | demonstrate explicit fallback; real VLM is not required |

The backup path must remain honest: a failed live subsystem may be explained,
but it must not be presented as a passing runtime acceptance.

