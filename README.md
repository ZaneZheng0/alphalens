# AlphaLens

AlphaLens 是一个面向上市公司事件研究的证据分析工作台。仓库当前完成
**M20 Selective Multimodal Evidence**：在 M19 Correction-Aware Temporal RAG、
M18 Research Controls、只读 SQL Market Tool、Durable Worker、Structured
Answer 与 Temporal / As-Of 检索之上，新增 text-first 视觉触发、单页
page/chart/table Artifact、不可变 PNG、精确 chart-to-table Cell 校验、
PDF.js 服务端 BBox 和保留文本证据的失败回退，完成 AC-04 的受控验收。

M15 的 Provider 只能输出 Section、Claim ID 和 Evidence ID；URL、PDF
页码、Block、Quote、BBox 和计算公式均由服务端解析。Citation、Numeric 与
Temporal Validators 全部通过后，答案才通过一个原子的
`answer.completed` 事件进入 Snapshot；不存在未经验证的
`answer.delta`。M16 只接受当前 Snapshot 中的 Citation ID，只读取服务端
同源不可变 `contentUrl`，并把 PDF.js 拆成按需加载的独立前端 Chunk。默认
Answer Provider 仍明确标注 `model_called = false`，因此当前结果证明的是
答案、引用、恢复和可视核验契约，而不是云端或本地生成模型质量。M17 明确采用
at-least-once 语义：已完成 Tool checkpoint 不重复执行，未提交的只读 Tool
可能在 lease 恢复后重试。M18 的 Rerun 和 Failed-Step Retry 都创建新的
持久 Task；后者只复用重新验证过的已完成 checkpoint。M19 保持 M7/M13
`PROGRESSES` 身份不变，在独立 correction corpus 中解析 `CORRECTS` 与
`SUPPLEMENTS`；字段未被列入更正时，原始 Evidence 仍然可用。M20 不修改
DocumentIR，视觉制品使用独立 Source → IR → Renderer → Artifact → PNG
身份链；text-only 为零视觉调用，失败时不输出未验证数字。**M11 的正式结论
仍是 `NO_RERANKER_PASSED`，在线链路继续保留 RRF。M20 的真实 VLM 和 Answer
Model 均为 disabled；项目尚未完成最终 8-12 公司语料、完整安全/性能批准
或生产批准**。

## Source of truth

- 产品与技术方案：`AlphaLens_PRD_v2.0.md`
- Development workflow：`AGENTS.md`
- 当前状态：`docs/STATUS.md`
- 架构决策：`docs/adr/`
- 执行计划：`docs/plans/`

## Implemented

```text
React Research Workbench
→ POST /api/v1/research/tasks
→ deterministic Apple 2024 Form 10-K fixture
→ GET completed Task Snapshot
→ structured ResearchAnswer and Claim
→ GET server-owned Citation metadata
→ manifest-backed document identity
→ controlled worker acquisition
→ SHA-256 verified immutable PDF
→ GET document metadata / full or ranged content
→ exact PyMuPDF runtime and committed parser config
→ deterministic page/block DocumentIR
→ immutable local or MinIO derived artifact
→ GET compact parse state
→ versioned structure-aware Parent-Child builder
→ canonical local or MinIO ChunkSet
→ GET compact context-unit state
→ gated BGE-M3 / Qwen3-Embedding candidate registry
→ deterministic non-semantic 1,024-d fixture EmbeddingSet
→ immutable local or MinIO embedding cache
→ Elasticsearch 8.19.0 + analysis-smartcn
→ strict SmartCN text + cosine HNSW dense-vector index
→ count / mapping / complete Child ID / alias verification
→ GET compact index audit state
→ stable Block-span Gold labels and annotated Hard Negatives
→ leakage-aware 20-case development Dataset
→ deterministic Recall@5/10, MRR, and NDCG@10
→ non-production lexical BM25 smoke Adapter
→ canonical Eval report and failure slices
→ GET compact retrieval Eval foundation state
→ canonical 10-document / two-company temporal corpus
→ bounded acquire / parse / chunk corpus Worker
→ strict event, relation, chronology, and split-isolation validation
→ 16-case multi-document stable-evidence Dataset with company held-out cases
→ GET compact temporal corpus foundation state
→ pinned BGE-M3 / Qwen3 dynamic-QInt8 ONNX CPU evaluation
  → pre-registered gate and deterministic foundation decision
  → GET cross-validated embedding selection foundation state
  → committed selected-Qwen foundation EmbeddingConfig
  → revalidated ten-document Qwen vector artifacts
  → canonical corpus embedding Manifest
  → immutable 2,610-Child Qwen Elasticsearch index
  → Mapping / Count / complete Child IDs / Alias publication gates
  → GET live selected-model index foundation state
  → deterministic QueryBundle and hard Metadata Filters
  → real SmartCN BM25 Top 30 and selected-Qwen Dense Top 30
  → deterministic application-layer RRF with contribution provenance
  → stable-Evidence development / held-out evaluation
  → validated frozen Retrieval Debug Case replay
  → pinned BGE Reranker v2 M3 / Qwen3 Reranker 0.6B profiles
  → exact 960-pair token preflight and dynamic-QInt8 ONNX CPU scoring
  → deterministic RRF-rank-preserving reranker provenance
  → strict held-out non-regression gate
  → NO_RERANKER_PASSED and RRF fallback decision
  → validated frozen Reranker Debug Case replay
  → frozen controlled-online-retrieval-v1 policy
  → deterministic safety / entity / date / As-Of Query Router
  → bounded AAPL/NVDA arbitrary-query API
  → lazy verified Qwen ONNX query embedding
  → online SmartCN BM25 + Qwen Dense + application RRF
  → immutable hit revalidation and RRF contribution provenance
  → Parent/neighbor Context Compiler with Evidence IDs and budget
  → clarification / refusal / deferred / 500 / 503 failure states
  → frozen temporal-as-of-resolution-v1 policy
  → explicit As-Of / publishedTo / reference-date cutoff
  → current / prior / historical / filtered-out / future timeline roles
  → adjacent evidence-backed PROGRESSES path validation
  → current-only or current-plus-prior Elasticsearch hard scope
  → 14-Case deterministic Temporal Eval with zero future leakage
  → bounded four-tool Single Agent state machine
  → Task Snapshot, cancellation, and replayable SSE
  → document plus market Calculation Evidence
  → provider-neutral structured Answer pipeline
  → Citation, Numeric, and Temporal Validators
  → server-owned source locator resolution
  → atomic validated answer completion without answer delta
  → route-restorable allowlisted Citation selection
  → lazy PDF.js cited-page rendering through immutable content API
  → normalized top-left BBox overlays and page/zoom navigation
  → separate deterministic calculation-Evidence navigator
  → PostgreSQL Task / Tool Call / Event / Job / Attempt persistence
  → independent Worker claim with SKIP LOCKED, lease, and heartbeat
  → bounded at-least-once recovery and immutable completed Tool checkpoints
  → durable Task history and replayable SSE across API/Worker restart
  → persisted submitted controls and normalized QueryBundle audit
  → privilege-separated allowlisted PostgreSQL market query
  → deterministic 5 / 10 / 20 / custom 1-20 session calculations
  → server-authoritative Price / Cumulative / Excess chart series
  → Task lineage, rerun, failed-step retry, and reused-checkpoint Events
  → separate real TransUnion correction corpus and policy
  → deterministic As-Of old / corrected / adopted field resolution
  → PARTIALLY_CORRECTED original plus unchanged-field preservation
  → conflict refusal and no-silent-merge behavior
  → synchronized original / amendment PDF.js comparison
  → 12-Case correction Eval and bounded AC-02 acceptance
  → selected evidence folio with source, parse, chunk, index, Eval, timeline,
  candidate-comparison, index-publication, hybrid-retrieval, reranker, and
  controlled-online-retrieval cards
```

已经实现：

- 固定公开文档 Fixture；
- 版本化来源 Manifest、准确字节数和 SHA-256；
- Worker 受控下载边界：HTTPS、Host allowlist、公共 IP、无重定向、超时、
  文件大小、MIME、PDF Magic Bytes 和 Hash 校验；
- 内容寻址对象键与幂等写入；
- 本地文件系统与 MinIO `DocumentObjectStore` Adapter；
- 文档元数据和 PDF Content API；
- 完整响应、单 Byte Range、不可变 Cache Header 和 ETag；
- PyMuPDF `1.28.0` 与 `pymupdf-v1` 配置双重锁定；
- `Document → Page → Block → Artifact` 的 Parser-independent DocumentIR；
- PDF 页索引、用户页码、PDF Page Label、源旋转和页面尺寸分离；
- 按渲染方向标准化的 `[0, 1]` 左上角坐标；
- Canonical UTF-8 JSON、DocumentIR Hash 和幂等派生对象键；
- 本地文件系统与 MinIO `DocumentIRStore` Adapter；
- `PARSED` / `PARTIALLY_PARSED` 结构质量状态及明确失败码；
- 文档解析状态 API；
- `parent-child-v1` 完整配置 Hash 和 `unicode-budget-v1` 确定性边界预算；
- 重复坐标带页眉页脚过滤、Parser Section Path 优先和确定性 Heading Fallback；
- Section-aware Parent、Page-local Child 和只用于长 Source Span 的少量 Overlap；
- Block ID、字符区间、页码和归一化 BBox 的完整回溯；
- Manifest 元数据生成且参与 Hash 的版本化 Contextual Prefix；
- Canonical UTF-8 ChunkSet、稳定 Parent/Child ID 和幂等派生对象键；
- 本地文件系统与 MinIO `ChunkSetStore` Adapter；
- 文档 Context Units 状态 API；
- M5 Fixture Index 的历史候选 Registry 仍保留
  `PENDING_HARD_NEGATIVE_EVAL`，避免把旧 Fixture Index 误报为 M8 结果；
- Candidate Registry 已绑定 M6 Dataset ID、版本和指纹，但状态明确为
  `FOUNDATION_DEVELOPMENT_ONLY`、`selection_eligible = false`；
- `deterministic-fixture-v1` 非语义 1,024 维 L2 归一化向量 Adapter；
- Canonical UTF-8 EmbeddingSet、完整配置指纹和幂等派生对象键；
- 本地文件系统与 MinIO `EmbeddingSetStore` Adapter；
- Elasticsearch `8.19.0` 官方 Python Client 和 `analysis-smartcn` 插件镜像；
- `dynamic: strict`、SmartCN、Cosine Dense Vector 和 HNSW Mapping；
- ChunkSet / EmbeddingSet / IndexConfig 联合 Index Identity；
- 不可变物理 Index、完整 Mapping `_meta`、Count、Child ID 集合和精确 ID Smoke；
- `alphalens_documents_current` Alias 原子切换和重跑完整性检查；
- 文档 Embedding / Index 状态 API；
- 20 条人工审计的金融检索问题、20 条 Required Evidence 和 20 条 Hard
  Negative；
- Gold 标签绑定稳定 `document_id`、Block ID、页码和精确字符区间，不绑定
  Chunk ID；
- Leakage Group 与 Near-Duplicate Group 跨 Split 拒绝；
- 当前单文档数据集明确只使用 `development` Split；
- Evidence Recall@5/10、MRR、NDCG@10、Hard Negative 与失败切片；
- Unicode NFKC、英文轻量词干和 CJK unigram/bigram 的确定性 Lexical BM25
  Smoke Adapter；
- Canonical Eval Report、Dataset/Corpus/Config 指纹和确定性 Run ID；
- Retrieval Eval Foundation API；
- 10 份官方 PDF 的版本化时序语料：Apple 6 份、NVIDIA 4 份；
- `parent-child-filings-v2` 显式支持 10-K / 10-Q，且不修改历史 v1；
- 只接受安全 Corpus filename 的批量 Worker，按确定性顺序执行 acquisition、
  DocumentIR 和 Parent-Child ChunkSet；
- 文档级与阶段级失败归因，以及 source / DocumentIR / ChunkSet 幂等重跑；
- 严格 `CorporateEvent`、`DocumentRelation` 和 Canonical Corpus/Batch
  契约；
- 两条 filing-reported 股票回购进展事件链与 8 条 `PROGRESSES`；
- 每条 Relation 的 Evidence Block 均在真实 source DocumentIR 中验证；
- Apple `development` / NVIDIA `held_out` 的公司与事件链隔离；
- 16 条多文档时序问题、21 条 Required Evidence、16 条 Hard Negative；
- 所有 M7 标签均通过真实 DocumentIR、当前 v2 Child coverage 和
  Hard-Negative 可独立排序校验；
- Temporal Corpus Foundation API；
- M8 正式选择结果保持只读，M9 使用独立
  `qwen3-embedding-0.6b-foundation-v1` 配置；
- 10 个 selected-Qwen `.npy` Artifact 的 Runtime、ChunkSet、Child 顺序、
  Hash、Shape、dtype、有限值和归一化复核；
- Canonical `qwen_embedding_corpus_foundation_v1` Manifest，绑定 10 份
  Filing、2,610 个 Child、M8 Report 与 Qwen Runtime；
- 独立 `elasticsearch-filings-foundation-v1` IndexConfig，避免覆盖历史
  M5 Fixture Alias；
- `alphalens_filings_v002_ca866c030b4e` 不可变物理索引和
  `alphalens_filings_foundation_current` 原子 Alias；
- M9 Mapping `_meta`、2,610 Count、完整 Child ID、精确 ID Smoke 和 Alias
  发布门禁；
- `GET /api/v1/indexes/foundation` 对 M8、M7、M9 报告和实时 Elasticsearch
  状态进行交叉验证；
- 前端 M9 Index Docket 展示 Qwen Runtime、Corpus、HNSW、发布链、检查项和
  `product retrieval = disabled` 边界；
- 冻结 QueryBundle、统一 Metadata Filter、SmartCN BM25 Top 30、Qwen Dense
  Top 30 与应用层等权 RRF `k=60`；
- RRF Child-ID 稳定 Tie Break，以及每个结果的 BM25/Dense Rank、Score、
  Weight 和 Contribution；
- 对全部 16 个冻结 Case 复算 Evidence Recall、MRR、NDCG、Hard Negative 与
  Zero-Hit；
- M10 Held-out 结果：BM25 Recall@10 `0.75`、Dense `0.875`、RRF `0.875`；
  RRF MRR `0.703125`、NDCG@10 `0.695469`；
- `GET /api/v1/evaluations/retrieval/hybrid/foundation` 对 M7/M8/M9/M10
  制品身份、逐 Case 指标、RRF 公式和实时 Alias 状态进行交叉验证；
- `GET /api/v1/retrieval/debug/cases/{case_id}` 返回冻结真实索引实验的
  BM25/Dense/RRF 排名、Source Span、Timing 与 RRF Contribution；
- 前端 Retrieval Observatory 展示策略指标、协议、可切换 Case、三路结果、
  Loading/Error/Empty 状态与非生产能力边界；
- M11 固定 BGE Reranker v2 M3 与 Qwen3 Reranker 0.6B 的模型、Tokenizer、
  ONNX Runtime、QInt8 图和评分契约；
- Qwen 全词表输出在量化前裁剪为最终位置 `no`/`yes` 两个 Logit；
- 对 16 个 Case、两款模型共 960 个 Pair 做精确 Token 预检，BGE 最大 659、
  Qwen 最大 988，零截断；
- 两款模型均只重排精确 M10 RRF Top 30，并保存 RRF Rank/Score、
  Reranker Rank/Score、Child、Parent、页码和 Source Span；
- M11 Held-out 结果：BGE Recall@10 `0.875`、MRR `0.645833`、
  NDCG@10 `0.695292`；Qwen Recall@10 `0.875`、MRR `0.382440`、
  NDCG@10 `0.492358`；
- BGE/Qwen 均因 NDCG@10 低于冻结 RRF `0.695469` 而失败，正式决策为
  `NO_RERANKER_PASSED`，`fallback_strategy=rrf`；
- `GET /api/v1/evaluations/reranker-selection/foundation` 复核 M10/M11
  制品、逐 Case 指标、RRF 来源和实时 Alias；
- `GET /api/v1/reranker/debug/cases/{case_id}` 返回 RRF/BGE/Qwen
  冻结排名及位次变化，不在 API 中加载模型；
- 前端 Reranker Audit 展示严格门禁轨道、`-0.000177` 临界失败、Qwen
  明显回退、Runtime 吞吐、可切换 Case 与非生产能力边界；
- `controlled-online-retrieval-v1` 固定 M7-M11 指纹、M10 检索参数、允许公司、
  安全边界、Context Budget 与明确的 no-answer/no-Agent 能力边界；
- Query Router 在模型调用前确定性解析 NFKC、语言、AAPL/NVDA、10-K/10-Q、
  绝对日期、As-Of、latest、text/temporal/agentic/multimodal Route；
- `POST /api/v1/retrieval/query` 对受控任意问题执行同一硬过滤下的真实
  SmartCN BM25 Top 30、Qwen Dense Top 30 与应用层 RRF；
- API 懒加载且逐文件验证 M8 选中的 Qwen ONNX Runtime；缺失或漂移以
  HTTP `503` 关闭失败，不影响 liveness；
- 每个 Elasticsearch Hit 都重新绑定不可变 Child、Parent、Document、
  ChunkSet、EmbeddingConfig、IndexConfig 和请求过滤；
- Context Compiler 对 RRF 结果去重，扩展 Parent/Neighbor，分配 E1-E6，
  记录 Coverage，并执行 9,000 Unicode Budget Units；
- 前端 M12 工作台展示 Route/Entity/Hard Scope/Runtime、六阶段执行轨道、
  三路在线排名、RRF Contribution、Context Inspector、Timing 与能力边界；
- 澄清、投资建议拒绝、Agent 延后和多模态延后路径均不会执行本次请求的
  Embedding、BM25、Dense、RRF 或 Context Compiler；
- 固定 BGE-M3 / Qwen3-Embedding-0.6B 模型与 Tokenizer Revision；
- ONNX Runtime `1.28.0`、CPUExecutionProvider、dynamic QInt8、AVX2、
  1,024 维、batch 4 的预注册 Runtime Profile；
- BGE `sentence_embedding` 与 Qwen `position_ids` + last-token pooling
  Direct ONNX Adapter；
- 2,610 个 Child 和 16 个 Query 的精确 Token 预检与零截断验证；
- 每文档不可变 `.npy` Vector Cache、Runtime Manifest 与文件 Hash 校验；
- Freeze Commit / clean worktree 门禁，以及只允许已提交配置的正式评测 CLI；
- 同 Corpus Lexical Reference、Development / Held-out 指标、中文 Slice、
  Hard Negative、Zero-Hit、门禁与 Tie Breaker 复算；
- Qwen `FOUNDATION_SELECTED_FOR_INDEXING`，同时保持
  `production_approved=false` 与 `retrieval_quality_claimable=false`；
- Embedding Selection Foundation API；
- FastAPI 研究任务、任务快照和 Citation API；
- Pydantic → OpenAPI → TypeScript 类型生成；
- PostgreSQL Task/Event/Tool/Job/Attempt 持久化与 Alembic Migration；
- 独立 Worker、`FOR UPDATE SKIP LOCKED`、lease/heartbeat、有限重试和
  lease-fenced checkpoint；
- 显式 Idempotency-Key、持久 Task History、API/Worker 重启恢复与 durable SSE；
- queued/running cancellation、双 Worker 单 lease 与 at-least-once 能力披露；
- Company、日期范围、As-Of、事件/文档类型、Benchmark 和 Event Window
  的结构化研究控件；
- 原始 `submittedFilters`、归一化 QueryBundle、Field Source、Warning 与最终
  Metadata Filter 的前后端审计；
- Alembic 市场/交易日/事件锚点/Query Audit 表和独立
  `alphalens_market_reader` 只读角色；
- 服务器拥有的参数化 SQL Template、statement timeout、row cap、审计与
  失败关闭边界；
- 5/10/20 与自定义 1-20 个交易日窗口、对齐 Session、缺失数据策略和完整
  Calculation Evidence；
- ECharts Price/Cumulative/Excess、Tooltip、DataZoom、事件锚点、窗口终点、
  键盘切换和图表失败隔离；
- 全任务 Rerun、失败步骤 Retry、Root/Parent lineage、`tool.reused` Event、
  Trace-ID 错误和终态 History 刷新；
- 三栏 Research Workbench；
- Claim 与 Evidence Panel 联动、来源 Hash、Parser、Context Units、Index
  Publication、Eval Foundation、可切换公司时间线与候选对比审计卡；
- 加载、错误、空状态和 Fixture 边界提示；
- 桌面端与移动端响应式布局；
- API、Worker、存储、前端交互和 Contract Drift 测试。

## Fixture

- Company：Apple Inc. (`AAPL`)
- Document：Apple Inc. 2024 Form 10-K
- Supported question：

```text
苹果在 2024 财年年报中披露的 2024 年 5 月新增股票回购授权额度是多少？
```

- Provenance：`data/manifests/apple-2024-10k.fixture.json`
- Source：Apple Investor Relations filing PDF
- Verified SHA-256：

```text
319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4
```

源 PDF、派生 DocumentIR、ChunkSet 和 EmbeddingSet 都不提交到仓库。只有显式
执行 Worker 命令时才会下载、解析、切分、生成 Fixture Vector 或构建索引；本地
文件写入 Git 已忽略的 `data/raw/`，Compose 默认写入 MinIO。

当前真实 Fixture 在 PyMuPDF `1.28.0` / `pymupdf-v1` 下已验证：

```text
PDF pages:       121
Text blocks:     2,139
Parse status:    PARSED
Parse quality:   1.0 structural score
Citation:        PDF page 22 / pageIndex 21 / printed page 19
```

`parse_quality` 只表示当前配置下的结构提取完整性，不表示语义准确率。

当前真实 Fixture 在 `parent-child-v1` 下已验证：

```text
Chunk config SHA-256: 31e07fd44cc95818b6d90100b3a3a89e20cfbe42f0824de647aa649758a7d7e8
ChunkSet SHA-256:     bfc5b1219385a701b87dea23fe32328e3e2d4988d869eeba91d1f7268f73511c
Parents:              238
Children:             394
Maximum Child units:  698
Excluded boilerplate: 57 Blocks
Source coverage:      1.0
```

这些数值是 `unicode-budget-v1` 的确定性边界单位，**不是 Embedding 模型的精确
Token 数，也不是检索质量指标**。

当前真实 Fixture 在 `deterministic-fixture-v1` 与 `elasticsearch-v1` 下已验证：

```text
Fixture registry snapshot: PENDING_HARD_NEGATIVE_EVAL
Embedding config SHA-256:  902266753f4d3e354fe16631125ba01849ff0a9cd566cbe05ef4806c6d4ef2c1
EmbeddingSet SHA-256:      ab0d1ba6b24edb87d9f4cf258e3462c2a2aa0931dca4e7a34161cfac036b69db
EmbeddingSet bytes:        4,720,443
Vectors / dimensions:      394 / 1,024
Zero vectors:              0
Duplicate vectors:         10 exact duplicate contextualized texts
Index config SHA-256:      ece4d864403f95eb3a5561c0a70c9546d49b1a714be8f067a662bd6dc14ad5ae
Index identity:            0b2a170efbaa2bff7d79932e538018ae3f17728ad6b1fa0f07b39ef53527114b
Physical index:            alphalens_documents_v001_0b2a170efbaa
Alias:                     alphalens_documents_current
Indexed documents:         394
Elasticsearch / plugin:    8.19.0 / analysis-smartcn
```

重复向量全部对应相同 `contextualized_content_hash`，不是已观察到的
Hash-to-vector 碰撞。以上是基础设施完整性结果，**不是语义 Embedding 或
Retrieval Eval 结果**。

当前真实 Fixture 的 M6 Eval Foundation 已验证：

```text
Dataset fingerprint:  66bf9b2dbb1a69ca3790501ecfe38dc72c12e4db3471d693e52ab654c8d335e0
Cases:                20 development cases
Evidence / negatives: 20 / 20
Languages:            16 English / 4 Chinese
Retriever fingerprint: 3b61aba17ebb8fa53faaf9f3e8ced9a8341ac8e8cb1b5f08a323a0a669e3e225
Run ID:               99d346b5dfd852398ffd9123dbba7224aae1a905e6196ae94aae9a8b4d937b00
Recall@5 / @10:       0.75 / 0.80
MRR / NDCG@10:       0.561667 / 0.619589
English Recall@10:    1.0
Chinese Recall@10:    0.0
```

这些是**确定性 Lexical BM25 评测管线 Smoke 结果**。中文 4 条 Zero-Hit
Bad Case 被故意保留，用于暴露英文原文、无翻译、无语义模型的边界。报告明确
设置。全部 20 个 Hard Negative 还经过当前 ChunkSet 校验，确保不会与其
对应正例落入同一个 Child，从而可以被检索器独立排序：

```text
production_retriever = false
semantic_model_used = false
production_candidate_models_evaluated = false
retrieval_quality_claimable = false
selection_eligible_dataset = false
```

## M7 temporal corpus foundation

M7 freezes the source and evaluation boundary before any large candidate-model
runtime is introduced:

```text
Corpus:              temporal_repurchase_foundation_v1
Companies:           2
Documents:           10 official PDFs
Events / relations:  2 / 8 PROGRESSES
Document split:      6 development / 4 held_out
Chunk configuration: parent-child-filings-v2

Dataset:              temporal_repurchase_heldout_foundation_v1
Cases:                16
Case split:           8 development / 8 held_out
Evidence / negatives: 21 / 16
Languages:            12 English / 4 Chinese
```

Verified canonical identities:

```text
Corpus fingerprint:
2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4

Batch report fingerprint:
bc9f07c66edf15a3c350d02e25ee42b1c3cb5dae5e79b531455cfdea28d8007f

ChunkConfig fingerprint:
6f6a565d1d9685f2f33b2b7bb5c8177ea0b20a542b20105ad0aed0e35bed871e

Dataset fingerprint:
3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d
```

The committed Batch Report is an idempotent rerun: all ten source objects, ten
DocumentIR artifacts, and ten ChunkSets resolved as `ALREADY_PRESENT`. Every source
Hash, parser/config identity, relation Evidence Block, Gold span, page/character
range, and current Child coverage was revalidated against the local canonical
artifacts.

The immutable M7 snapshot deliberately records the pre-M8 state:

```text
MODEL_SELECTION_NOT_RUN
ADVERSARIAL_SPLIT_DEFERRED
temporalRagAvailable = false
productRetrievalAvailable = false
```

NVIDIA held-out labels are frozen evaluation inputs. They must not be used to tune
prompts, ChunkConfig, retrieval weights, thresholds, or candidate-selection policy.

## M8 pinned embedding selection

M8 evaluates the exact deployment profiles that this repository can reproduce:

```text
Candidates:           BGE-M3 / Qwen3-Embedding-0.6B
Runtime:              ONNX Runtime 1.28.0 / CPUExecutionProvider
Quantization / ISA:   dynamic QInt8 / AVX2
Dimensions / batch:   1,024 / 4
Corpus:               10 filings / 2,610 Children
Case split:           8 Apple development / 8 NVIDIA held_out
Input truncations:    0
```

Formal result:

| Candidate | Split | Recall@10 | MRR | NDCG@10 | HN outrank | Zero hit |
|---|---|---:|---:|---:|---:|---:|
| BGE-M3 | development | 0.937500 | 0.590774 | 0.671377 | 0.000000 | 0 |
| BGE-M3 | held_out | 0.625000 | 0.179167 | 0.281817 | 0.000000 | 3 |
| Qwen3-Embedding-0.6B | development | 0.750000 | 0.427083 | 0.476574 | 0.125000 | 2 |
| Qwen3-Embedding-0.6B | held_out | 0.875000 | 0.625000 | 0.677109 | 0.125000 | 1 |

```text
Decision:                    FOUNDATION_SELECTED_FOR_INDEXING
Selected candidate:          qwen3-embedding-0.6b
Production approved:         false
Retrieval quality claimable: false
Final test available:        false
Product retrieval available: false
```

The read-only
`GET /api/v1/evaluations/embedding-selection/foundation` endpoint loads the frozen
Config, M8 Report, Lexical Reference, M7 Dataset, and Corpus; recomputes every
Candidate Case against stable Evidence labels; rejects company-filter, gate,
decision, source, and fingerprint drift; and returns only a compact audit projection.

Runtime throughput is one local CPU cache-build observation, not online latency,
concurrency, GPU, or SLA evidence. The NVIDIA held-out set contains one company and
eight cases, so this is one foundation-selection observation rather than an unbiased
final test.

## M9 selected-model corpus index

M9 consumes the selected Qwen candidate without changing the formal M8
experiment:

```text
M8 Config fingerprint:       bf96c431ddfd15b9…3986bc
M8 Report fingerprint:       42a1b87ea10be603…24fe6
Qwen Runtime fingerprint:    cc00e3edc93849cde…501d67
M9 EmbeddingConfig:          qwen3-embedding-0.6b-foundation-v1
Embedding Manifest:          82c1edabf78dd508…78393b
Index identity:              ca866c030b4ea595…738a37
Physical index:              alphalens_filings_v002_ca866c030b4e
Alias:                       alphalens_filings_foundation_current
Source documents / Children: 10 / 2,610
```

The bounded Worker command requires every selected Qwen vector cache to match its
exact Runtime Manifest, ChunkSet Hash, ordered Child IDs, float32 shape, file Hash,
and normalization contract. It then creates or re-verifies one immutable physical
index, checks Mapping `_meta`, Count, complete Child IDs, exact-ID access, and only
then publishes the Alias.

The read-only `GET /api/v1/indexes/foundation` endpoint cross-validates the M7
Corpus/Batch, M8 Config/Report, M9 EmbeddingConfig/Manifest/Index Report, and the
live Elasticsearch Mapping, Count, plugin, and Alias target.

## M10 real-index hybrid retrieval

M10 preserves the M7 Dataset, M8 selection, and M9 index identities and measures
three retrieval strategies against the same immutable Alias:

```text
Config fingerprint:  7ca82b05dadfdcd7…7751d
Report fingerprint:  19dfa4863fbd27e4…f759f
Run ID:              17865974c0a3f017…382e2
Experiment commit:   74d0c705db1e8c16909a0c96059e81798eba5b81
Cases:               8 Apple development / 8 NVIDIA held_out
Corpus:              10 filings / 2,610 Children
```

| Strategy | Held-out Recall@10 | MRR | NDCG@10 | HN outrank | Zero hit |
|---|---:|---:|---:|---:|---:|
| SmartCN BM25 | 0.750000 | 0.458333 | 0.470754 | 0.375000 | 2 |
| Qwen Dense | 0.875000 | 0.437829 | 0.548260 | 0.375000 | 0 |
| Application RRF | 0.875000 | 0.703125 | 0.695469 | 0.250000 | 1 |

The pre-registered RRF gate passed, including held-out Chinese Recall@10 `0.50`
and non-regression against the better single retrieval lane. The resulting decision
is `RRF_FOUNDATION_ACCEPTED_FOR_NEXT_STAGE`, which permits a later reranker
experiment but is not a production approval.

The read-only summary and Debug APIs validate the canonical report, recompute
stable-Evidence metrics and RRF contributions, and verify the live Elasticsearch
Mapping, document count, plugin, physical index, and single Alias target before
serving data.

See `docs/eval/M10-real-index-hybrid-retrieval.md`.

## M11 Cross-Encoder reranker selection

M11 preserves the full M10 retrieval run and evaluates only an added ordering
stage:

```text
Config fingerprint:      02aee291d90c6d3a…b4bbd7
Report fingerprint:      b406f4a4357bb119…9a2de
Run ID:                  8584b318b4412d32…abf0cd
Experiment commit:       e883cd5da88e39fac9747bd5d3cee4dbed9411bb
Candidate pool:          16 Cases × M10 RRF Top 30
Runtime:                 ONNX Runtime 1.28.0 / CPU / dynamic QInt8 / AVX2
Pair preflight:          960 total / zero truncation
```

| Strategy | Held-out Recall@10 | MRR | NDCG@10 | Delta from RRF | HN outrank |
|---|---:|---:|---:|---:|---:|
| Frozen RRF | 0.875000 | 0.703125 | 0.695469 | 0.000000 | 0.250000 |
| BGE Reranker v2 M3 | 0.875000 | 0.645833 | 0.695292 | -0.000177 | 0.125000 |
| Qwen3 Reranker 0.6B | 0.875000 | 0.382440 | 0.492358 | -0.203111 | 0.250000 |

The pre-registered gate required NDCG@10 to be at least the RRF baseline.
Therefore both candidates failed and the formal decision is:

```text
NO_RERANKER_PASSED
selected_candidate_id = null
fallback_strategy = rrf
production_approved = false
```

BGE's near-tie was not rounded into a pass and the gate was not changed after
measurement. The read-only API revalidates the M10 Alias, M11 report, stable
labels, source RRF ranks/scores, candidate gates, and decision before exposing
the result.

See `docs/eval/M11-cross-encoder-reranker-selection.md`.

## M12 Controlled online retrieval

M12 preserves every M7-M11 artifact identity and turns the accepted RRF
foundation into a bounded live path:

```text
Config fingerprint:      3eae80327f9674bb…187ed7c4
Endpoint:                POST /api/v1/retrieval/query
Supported companies:     AAPL / NVDA
Supported filings:       10-K / 10-Q
Embedding Runtime:       Qwen3-Embedding-0.6B / ONNX Runtime 1.28.0
Search:                  SmartCN BM25 Top 30 + Dense Top 30
Fusion:                  application RRF k=60
Context:                 up to 6 Evidence / 6 Parent groups / 9,000 units
Reranker:                disabled by NO_RERANKER_PASSED
Answer generation:       disabled
```

```text
bounded query
→ safety / entity / Route / date resolver
→ identical hard metadata filters
→ lazy verified Qwen query embedding
→ SmartCN BM25 + Qwen HNSW
→ deterministic RRF with contribution trace
→ immutable Child validation and deduplication
→ Parent / neighbor expansion
→ deterministic ContextPack
```

Requests without one supported company return `CLARIFICATION_REQUIRED`.
Investment advice and price-prediction requests return `REFUSED`.
Agent-market-data and visual-analysis routes return `ROUTE_DEFERRED`.
None of those stopped paths execute retrieval for that request. Missing or drifted
local Qwen files and unavailable Elasticsearch fail closed instead of silently
falling back to an unverified model or index.

The local Compose acceptance executed arbitrary AAPL and NVDA questions plus an
Apple As-Of request. Each executable request returned three live lanes and up to
six server-owned Evidence IDs. These are single-machine functional observations,
not online p95/p99, concurrency, GPU, or SLA measurements.

See `docs/eval/M12-controlled-online-retrieval.md`.

## Explicit M12 boundary

当前没有实现：

- MinerU、OCR、Docling、VLM、Parser Router 或表格重建；
- 页图、表格/图片 Artifact 物化；
- 生产批准的 EmbeddingConfig 或产品检索索引；
- GPU/CUDA Profile，或 FP32/GPU 与 dynamic-QInt8 CPU 的等价性结论；
- 第三家隔离公司或 Adversarial Dataset；
- 真实 correction filing，以及 `CORRECTS`、`SUPERSEDES`、`CANCELS` 关系；
- Semantic Chunking、RAPTOR、Late Chunking 或模型生成摘要；
- 通过门禁并被启用的在线 Cross-Encoder Reranker；
- 关系级 As-Of 状态解析、`PROGRESSES` 遍历、修订冲突处理或 Temporal
  ResearchAnswer；
- 无偏 Final-Test、跨公司 Adversarial Eval 或生产质量结论；
- 答案质量、Citation 质量、在线延迟、并发或 SLA 结论；
- PostgreSQL 文档/摄入任务持久化；
- Worker Job、队列或 SSE；
- LLM ResearchAnswer、答案验证器或模型生成 Citation；
- PDF.js、页码跳转或 Bounding Box 高亮；
- 解析失败历史或 Worker Job 的 PostgreSQL 持久化；
- Agent 工具执行或多模态模型分析。

M10/M11 的 Debug API 仍只重放冻结实验。只有 M12
`POST /api/v1/retrieval/query` 会在 API 进程中懒加载选中的 Qwen Embedding，
并执行受控在线 BM25/Dense/RRF；两款 Cross-Encoder 始终不会加载。

API 返回以下机器可读声明，防止界面误报能力：

```json
{
  "mode": "deterministic_fixture",
  "retrievalPerformed": false,
  "modelCalled": false,
  "citationResolution": "server_fixture"
}
```

## Repository

```text
apps/web                              React/Vite workbench
services/api                          FastAPI fixture, artifact, Eval, and corpus audit APIs
services/worker                       Single-document and bounded corpus pipeline CLIs
packages/python/alphalens-core        Artifact, index, temporal, and provider Adapter contracts
packages/python/alphalens-eval        Stable-evidence Dataset, metrics, and report contracts
packages/typescript/api-client        Generated OpenAPI client
data/manifests                        Public-source provenance
data/corpora                          Versioned temporal corpus and batch audit report
data/eval                             Development/held-out Datasets and smoke report
docs/adr                              Architecture decisions
docs/plans                            Milestone execution plans
```

## Requirements

- Node.js 24+
- pnpm 11+
- Python 3.13
- uv
- Docker Desktop with Docker Compose

## Install

```powershell
pnpm install
uv sync --all-packages
Copy-Item .env.example .env
```

## Acquire the verified source locally

The command accepts a safe manifest filename, not a URL:

```powershell
uv run python -m alphalens_worker.ingestion `
  --manifest apple-2024-10k.fixture.json
```

First success:

```text
status = STORED
```

Repeated execution:

```text
status = ALREADY_PRESENT
```

Normal tests never call the live public source.

## Parse the acquired source

The parsing command accepts the same safe Manifest filename and never accepts a
caller-provided path:

```powershell
uv run python -m alphalens_worker.parsing `
  --manifest apple-2024-10k.fixture.json
```

First success:

```text
artifact_status = STORED
parse_status = PARSED
```

Repeated execution resolves the same source/config cache key:

```text
artifact_status = ALREADY_PRESENT
```

## Build deterministic context units

The chunking command accepts the same safe Manifest filename and consumes only the
canonical DocumentIR:

```powershell
uv run python -m alphalens_worker.chunking `
  --manifest apple-2024-10k.fixture.json
```

First success:

```text
artifact_status = STORED
chunk_status = CHUNKED
```

Repeated execution resolves the exact DocumentIR Hash and full ChunkConfig fingerprint:

```text
artifact_status = ALREADY_PRESENT
```

## Build deterministic fixture embeddings

This command consumes only the exact canonical ChunkSet. It does not download or call
a production model:

```powershell
uv run python -m alphalens_worker.embedding `
  --manifest apple-2024-10k.fixture.json
```

First success returns `artifact_status = STORED`; repeated execution returns
`ALREADY_PRESENT` with the same EmbeddingSet SHA-256.

## Publish the versioned Elasticsearch index

Start Elasticsearch with the committed SmartCN image, then build and verify the
identity-derived physical index:

```powershell
docker compose up -d --build --wait
uv run python -m alphalens_worker.indexing `
  --manifest apple-2024-10k.fixture.json
```

Publication occurs only after plugin, Mapping `_meta`, document count, complete Child
ID set, and exact-ID smoke checks pass. The stable Alias is switched atomically.

## Run the M6 Eval foundation

After the canonical Apple DocumentIR and ChunkSet exist locally, re-author and verify
the stable labels:

```powershell
$documentIr = (
  Get-ChildItem -Recurse -File `
    data/raw/documents/document_apple_2024_10k/derived/document-ir |
  Where-Object { $_.Name -notlike '*.metadata.json' }
).FullName

$chunkSet = (
  Get-ChildItem -Recurse -File `
    data/raw/documents/document_apple_2024_10k/derived/chunk-set |
  Where-Object { $_.Name -notlike '*.metadata.json' }
).FullName

uv run python scripts/author_m6_gold_dataset.py `
  --document-ir $documentIr `
  --chunk-set $chunkSet `
  --output data/eval/gold/finance-hard-negative-foundation-v1.json
```

Run the committed non-production lexical baseline:

```powershell
uv run python -m alphalens_eval `
  --dataset data/eval/gold/finance-hard-negative-foundation-v1.json `
  --config configs/eval/lexical-bm25-smoke-v1.json `
  --document-ir "document_apple_2024_10k=$documentIr" `
  --chunk-set "document_apple_2024_10k=$chunkSet" `
  --executed-on 2026-08-02 `
  --output data/eval/runs/lexical-bm25-smoke-v1.json
```

See `data/eval/README.md` and `docs/eval/M6-lexical-bm25-smoke.md`.

## Build and validate the M7 temporal corpus

The corpus command accepts a safe committed corpus filename, never an arbitrary URL
or filesystem path:

```powershell
uv run python -m alphalens_worker.corpus `
  --corpus temporal-repurchase-foundation-v1.json
```

It resolves each versioned source Manifest in deterministic order, then performs:

```text
acquire immutable PDF
→ parse canonical DocumentIR
→ build parent-child-filings-v2 ChunkSet
→ verify relation Evidence Blocks
→ emit canonical per-document Batch outcomes
```

Re-running an already materialized corpus returns `ALREADY_PRESENT` for all three
artifact stages. No EmbeddingSet or Elasticsearch index is built by this command.

After all local artifacts exist, validate Corpus, Batch, Relation, Dataset, exact
Evidence spans, and current Child coverage together:

```powershell
uv run python scripts/validate_m7_temporal_foundation.py
```

See `data/corpora/README.md` and
`docs/eval/M7-temporal-heldout-foundation.md`.

## Run the M18 workbench

API:

```powershell
uv run uvicorn alphalens_api.main:app `
  --app-dir services/api/src `
  --reload
```

Web:

```powershell
pnpm dev:web
```

Open:

```text
http://127.0.0.1:5173/research
```

The first card runs a bounded Apple/NVIDIA filing-event query through the M18
answer-and-evidence workflow. It creates a Task Snapshot, executes exactly four server-owned Typed
Tools, records immutable SSE events, constructs six answer sections and Claims,
validates Citation/Numeric/Temporal support, resolves six server-owned
Citations, and publishes one atomic `answer.completed` event. Try
`Apple · 20D event`, `NVIDIA · SOXX 10D`, `Need As-Of`, and `Direct retrieval`
to inspect controls, execution, clarification, and route boundaries. Refresh `/tasks/:taskId` to
verify PostgreSQL Snapshot recovery and SSE replay across API restart. The
durability strip exposes Job status, attempt/max-attempt, recovery count,
at-least-once semantics, and lease-fenced execution. Submitted and normalized
filters are displayed separately; the market card exposes the reader role,
query audit, missing-session policy, server-computed series, and Price,
Cumulative Return, and Excess Return modes. History supports navigation,
rerun, failed-step retry, lineage, and Trace-ID debugging.

The second card runs a real bounded NVIDIA query through Query Router, optional
Temporal / As-Of resolution, Qwen, BM25/Dense/RRF, and Context Compiler. Try
`Apple · As-Of`, `Clarification`, and `Safety boundary` to inspect current/prior
selection, excluded future filings, relation Evidence, hard retrieval scope,
and stopped execution states. The same page retains the M1-M11 audit surfaces
below it.

Run the fixed research question, select the `E1 / PDF 22` citation, and inspect the
server-resolved evidence folio. When local acquisition, parsing, and chunking have
completed and M5 artifacts are available, the folio shows the immutable source record,
exact DocumentIR parser contract, Parent-Child Context Units, gated Fixture Embedding,
SmartCN/HNSW Mapping, indexed Child count, Alias state, stable Gold Dataset, lexical
smoke metrics, and language calibration. The M7 Temporal Corpus card exposes the
Apple/NVIDIA company-isolated split, filing timeline, `PROGRESSES` edges, relation
 Evidence markers, and its frozen pre-M8 boundary. The M8 Selection Docket compares
BGE and Qwen against the same held-out gate, including Recall/MRR/NDCG, Zero-Hit,
Hard Negative, Chinese Recall, pinned revisions, runtime throughput, the selected
foundation candidate, and explicit no-production/no-product-retrieval disclosures.
The M9 Index Docket separately verifies that the selected Qwen vectors now own the
10-Filing / 2,610-Child immutable HNSW index and current Alias, while keeping the
fixed answer path disabled. The M10 Retrieval Observatory then compares the measured
SmartCN BM25, Qwen Dense, and application-layer RRF results, allows switching among
the 16 frozen QueryBundles, and displays rank/source/contribution provenance without
claiming an arbitrary live-query API. The M11 Reranker Audit adds the frozen RRF,
BGE, and Qwen ordering comparison, exact NDCG deltas, runtime observations,
pre-registered gate failures, and per-result rank movement while keeping RRF as the
explicit fallback. The M12 Controlled Retrieval card then executes arbitrary bounded
AAPL/NVDA questions and exposes the Router ledger, identical hard filters, three live
lanes, RRF contributions, Parent/neighbor expansion, Context budget, and server-owned
Evidence IDs without generating an answer. M13 adds a Temporal Inspector with the
effective cutoff/source, current/prior observations, complete availability timeline,
excluded future filings, Evidence-backed `PROGRESSES` path, and the explicit
`PROGRESSES != SUPERSEDED` boundary. M14 adds the bounded Agent flight recorder,
four Typed Tool cards, cancellation states, replayable SSE event tape, and the
validated document-plus-market calculation ledger. M15 adds the six-section
ResearchAnswer, Claim-Level Citation disclosures, deterministic offline-provider
ledger, 60-check Validation ledger, server-owned locator boundary, and explicit
 no-answer-delta state. M16 adds URL-owned Citation selection, lazy PDF.js loading,
 page/zoom controls, normalized BBox overlays, immutable-source metadata, and a
 separate calculation-Evidence ledger. M17 adds PostgreSQL Task/Job state,
 independent Worker execution, durable history/SSE, cancellation, attempts,
 and visible recovery/retry state. M18 adds persisted Research Controls,
 Submitted Request / Normalized QueryBundle comparison, privilege-separated
 SQL market queries, 5/10/20/custom windows, server-authoritative ECharts,
 Task lineage, rerun, and safe failed-step checkpoint reuse.

## Run the M19 correction workbench

Open:

```text
http://127.0.0.1:5173/corrections
```

The dedicated workbench exposes six bounded examples:

- `Original only`: returns Q3 2023 goodwill impairment `$495.0m` and excludes
  the future amendment;
- `Correction adopted`: returns `$414.0m`, old `$495.0m`, adjustment
  `-$81.0m`, and original status `PARTIALLY_CORRECTED`;
- `Unchanged revenue`: preserves original revenue `$968.7m` because it is
  outside explicit correction scope;
- `Later confirmation`: includes the Q3 2024 supplement while keeping the
  adopted value stable;
- `Need As-Of`: returns `NEEDS_CLARIFICATION`;
- `Before first source`: returns `NO_DOCUMENT` without fabricating a value.

The page renders the As-Of version tape, relation scope, field redline,
unchanged-field ledger, Evidence selector, and synchronized original/amendment
PDF.js viewers. Shared zoom and page offset never replace the independent
server-owned pages, Blocks, quotes, and BBoxes. The route restores question,
As-Of, and audited field from URL state.

This is one real company chain with five manually reviewed fields. It is not an
automatic arbitrary-table correction extractor or the M21 final corpus.

## Run the M20 visual Evidence workbench

Open:

```text
http://127.0.0.1:5173/multimodal
```

The workbench exposes four bounded examples:

- `Chart audited`: routes to Apple 2024 Form 10-K PDF 23, spends one visual
  call, and validates `430 / 210 / 322` against exact source-table Cells;
- `Table evidence`: returns the authoritative structured table and table
  Artifact;
- `Text only`: keeps the visual path off with `0/0` calls;
- `Visual failure`: preserves text and the immutable PDF while returning no
  unverified numeric values.

The page renders the text-first trigger trace, immutable chart image,
structured React table, numeric Cell ledger, preserved text Evidence, and
PDF.js chart BBox. It never executes the server Markdown projection.

The accepted source is one manually reviewed Apple page. The deterministic
offline Provider does not represent a real VLM or general visual-document
quality.

## Docker Compose and MinIO

Compose uses MinIO for document objects by default:

```powershell
docker compose up -d --build --wait
docker compose run --rm --no-deps worker `
  uv run --no-sync python -m alphalens_worker.ingestion `
  --manifest apple-2024-10k.fixture.json
docker compose run --rm --no-deps worker `
  uv run --no-sync python -m alphalens_worker.parsing `
  --manifest apple-2024-10k.fixture.json
docker compose run --rm --no-deps worker `
  uv run --no-sync python -m alphalens_worker.chunking `
  --manifest apple-2024-10k.fixture.json
docker compose exec -T worker `
  uv run --no-sync python -m alphalens_worker.embedding `
  --manifest apple-2024-10k.fixture.json
docker compose exec -T worker `
  uv run --no-sync python -m alphalens_worker.indexing `
  --manifest apple-2024-10k.fixture.json
docker compose exec -T worker `
  uv run --no-sync python -m alphalens_worker.corpus `
  --corpus temporal-repurchase-foundation-v1.json
docker compose exec -T worker `
  uv run --no-sync python -m alphalens_worker.foundation_index `
  --published-on 2026-08-03
```

Downloaded objects remain runtime data and are not baked into the image.

## API

```text
GET  /api/v1/health/live
GET  /api/v1/health/ready
GET  /api/v1/documents/{document_id}
GET  /api/v1/documents/{document_id}/content
GET  /api/v1/documents/{document_id}/parse
GET  /api/v1/documents/{document_id}/chunks
GET  /api/v1/documents/{document_id}/index
GET  /api/v1/evaluations/retrieval/foundation
GET  /api/v1/evaluations/embedding-selection/foundation
GET  /api/v1/corpora/temporal/foundation
GET  /api/v1/indexes/foundation
GET  /api/v1/evaluations/retrieval/hybrid/foundation
GET  /api/v1/retrieval/debug/cases/{case_id}
GET  /api/v1/evaluations/reranker-selection/foundation
GET  /api/v1/reranker/debug/cases/{case_id}
POST /api/v1/retrieval/query
POST /api/v1/research/tasks
GET  /api/v1/research/tasks/history
GET  /api/v1/research/tasks/{task_id}
GET  /api/v1/research/tasks/{task_id}/events
POST /api/v1/research/tasks/{task_id}/cancel
POST /api/v1/research/tasks/{task_id}/rerun
POST /api/v1/research/tasks/{task_id}/retry-failed-step
GET  /api/v1/citations/{citation_id}
POST /api/v1/temporal/corrections/query
GET  /api/v1/evaluations/corrections/foundation
POST /api/v1/multimodal/query
GET  /api/v1/multimodal/artifacts/{artifact_id}/content
GET  /api/v1/evaluations/multimodal/foundation
```

Interactive API documentation:

```text
http://127.0.0.1:8000/api/v1/docs
```

## Contract generation

```powershell
uv run python scripts/export_openapi.py
pnpm generate:api-client
```

The CI Contract Drift job fails when generated OpenAPI or TypeScript declarations are
not committed.

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/validate_m7_temporal_foundation.py
uv run python scripts/validate_m10_hybrid_retrieval.py
uv run python scripts/validate_m11_reranker_selection.py
uv run python scripts/validate_m12_controlled_retrieval.py
uv run python scripts/validate_m13_temporal_asof.py
uv run python scripts/validate_m14_single_agent.py
uv run python scripts/validate_m15_answer_validation.py
uv run python scripts/validate_m17_durable_execution.py
uv run python scripts/validate_m18_research_controls_sql_chart.py
uv run python scripts/validate_m19_correction_temporal_rag.py
uv run python scripts/validate_m20_selective_multimodal.py

docker compose config --quiet
docker compose build web api worker elasticsearch
```

Or:

```powershell
.\scripts\check.ps1
```

## Next milestone

M21 expands the bounded acceptance foundations into the final corpus and
company/event-chain-isolated split:

```text
8-12 companies across at least 3 industries
→ 100-180 immutable documents
→ 20-40 event/correction chains
→ industry benchmarks and market calendars
→ approximately 200 stable-Evidence Cases
→ development / held-out / adversarial / untouched-final isolation
→ immutable corpus, index, Dataset, and split identities
```

Unified Eval/security/performance approval and product operations remain
M22-M23. Production approval remains false until those gates pass.
