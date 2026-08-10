# AlphaLens verified project highlights

These bullets are intentionally conservative and were audited against the
accepted M21/M22/M23 reports on 2026-08-08. Before submission, rerun the
read-only Validators on the publication commit. Do not replace the boundary
language with production, internal-company, SLA, or real-model claims.

## Recommended concise summary

- 独立设计并实现 AlphaLens 上市公司事件研究 RAG 工作台，基于 React、TypeScript、FastAPI、PostgreSQL、Elasticsearch、MinIO 与独立 Python Worker，打通公开 Filing 的 Manifest/Hash、PyMuPDF DocumentIR、结构感知 Parent-Child、Qwen ONNX 向量、BM25/Dense/RRF、ContextPack 与 Claim-Level Citation；最终语料范围为 11 家公司、3 个行业、123 份不可变文档、31 条事件链和 58,269 个 Child。

- 设计时序版本与有限 Agent 主链路：先按 As-Of 和文档关系排除未来信息，再通过 4 个 Typed Tools 完成 Filing 检索、证据检查、只读 SQL 行情查询和确定性事件收益计算；使用 PostgreSQL 租约 Job、幂等 SSE、取消/重试/故障恢复、Numeric/Temporal/Citation Validator 将任务过程和最终答案做成可回放证据链。

- 构建面向 AI 全栈岗位的可解释前端与 Eval/Operations 控制面：实现 PDF.js 页码/BBox 引用导航、原文/更正并排、ECharts 事件窗口、选择性多模态图表/表格证据、BM25/Dense/RRF/Reranker 消融、Bad Case 注释和 123 文档运维台；通过 Admin/CSRF、请求限额、注入/任意工具/路径/Citation/HTML/日志安全用例与固定 CLI 边界，明确保持真实 Answer LLM、真实 VLM 和生产批准关闭。

## Optional metric-backed highlight

- 构建按公司/事件链隔离的 200 Case 统一评测与可视化 Bad Case 工作流：一次性 Final Retrieval 在 15 条可检索 final-test Case 上取得 RRF Recall@10 `0.966667`，Unified Eval 为 `190/200` PASS，并保留 10 条真实 Bad Case；同时完成 7/7 本地恢复探针与 14/14 固定安全 Case。所有数字均来自冻结报告，明确不宣称生产 SLA，且本机 Hybrid Retrieval P95 `4255.665 ms` 未达到初始 `800 ms` 目标。

## Frontend-focused summary

- 使用 React 19、TypeScript、Vite、TanStack Query、Zustand、PDF.js 与 ECharts 构建事件研究工作台，将 QueryBundle、Durable Task、Tool Call、SSE Event、ResearchAnswer、Citation、Correction 和 Market Series 建模为独立状态域；支持刷新恢复、重复事件幂等、Task lineage、整任务重跑、失败步骤重试与 Trace-ID 错误定位。

- 实现服务端权威 Citation Navigator：模型只输出 Evidence/Citation ID，前端从 API 获取文档、页码、Quote 与归一化 BBox，在 PDF.js 不同缩放和路由刷新下完成定位；同时实现原始/更正 Filing 双 PDF 同步浏览、字段 Redline 和行情图/证据联动。

- 将 Debug、Eval 与 Operations 做成产品界面而非日志页面：可交互比较 BM25/Dense/RRF/被拒绝 Reranker、Child-only/Parent 扩展和选择性视觉路由，查看 200 Case 的 split/category/Bad Case；Operations 仅允许枚举动作并展示 Source→IR→Chunk→Vector→Index 身份，不解析模型 Markdown 为可执行 HTML。

## AI full-stack-focused summary

- 设计“模块化单体 + 独立 Worker”的 RAG 架构，使用 PostgreSQL 作为 Durable Task/Job/Event/Tool/Operation 状态源，Elasticsearch 同时承载 SmartCN BM25、Qwen Dense、Metadata Filter 与不可变 Index/Alias，MinIO/本地 raw store 保存可校验 Source、Viewer、IR 和视觉 Artifact。

- 在检索链中采用结构感知 Parent-Child：Child 用于精细召回，Parent/neighbor 用于恢复上下文；对 BM25、Dense、应用层 RRF、BGE/Qwen Embedding 与两款 Cross-Encoder 做冻结评测，Reranker 未通过非回退门禁时保留 RRF，而不是为了项目复杂度强行上线。

- 构建 200 Case 的稳定 Evidence Dataset，按公司和事件链隔离 development、held-out、sealed final-test 与 adversarial split；统一记录 Retrieval、Temporal、Agent、Answer/Citation、Multimodal、Abstention、安全、P50/P95、恢复探针、Token 与成本边界，并保持 final holdback 不参与调参。

## One-line project summary

> AlphaLens 是一个基于公开 Filing 和冻结行情证据的上市公司事件研究 RAG 原型，重点解决 As-Of/字段级更正、有限 Agent 工具调用、确定性收益计算、选择性多模态和可回到 PDF 原文的 Claim-Level Citation。

## Metric publication rule

Only insert quality or latency values copied from these immutable final files:

- `data/eval/runs/unified-eval-v1.json`;
- `data/eval/runs/final-retrieval-v1.json` and its matching acceptance report;
- `data/eval/runs/m22-performance-acceptance-v1.json`;
- `data/eval/runs/m22-security-acceptance-v1.json`;
- `data/eval/runs/m23-document-operations-acceptance-v1.json`.

Before using a number, record:

- metric name and exact split/category;
- sample count;
- baseline and candidate identity;
- whether higher or lower is better;
- report fingerprint and Git SHA;
- limitation, especially for local timing and deterministic providers.

Do not write “提升 X%” by subtracting two unrelated metrics or comparing a
development result to a final-test result. Do not describe the local performance
report as a target pass: Hybrid Retrieval P95 is `4255.665 ms`, above the initial
`800 ms` development target.

## Unsupported claims

- “公司内部量化投研系统”;
- “生产级高并发” or “生产 SLA”;
- “企业级权限系统”;
- “真实 VLM/大模型已达到某准确率” when the deterministic adapter ran;
- “GraphRAG/多 Agent”;
- “完全消除幻觉”;
- “自动生成交易信号” or “可用于投资决策”;
- “实时行情” when the accepted source is a committed immutable snapshot;
- any metric not reproduced from the submitted commit;
- “所有性能目标均达标” or omission of the measured Hybrid Retrieval latency gap.

## Thirty-second project introduction

> AlphaLens 没有停在聊天框。项目从公开 SEC Filing 开始，完成可校验数据摄入、DocumentIR、Parent-Child、BM25/Dense/RRF 和时序 As-Of；复杂问题由一个有限 Agent 调用文档、只读行情 SQL 和确定性计算工具。前端重点是 Durable SSE 状态、PDF.js Citation/BBox、版本时间线、行情图、Eval 和运维台。最终使用公司/事件链隔离的 200 Case 做统一评测，保留 10 条真实 Bad Case，并明确关闭真实 Answer Model、真实 VLM、未通过门禁的 Reranker 和生产批准，避免发布未经验证的能力声明。
