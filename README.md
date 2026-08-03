# AlphaLens

AlphaLens 是一个面向上市公司事件研究的证据分析工作台。仓库当前完成
**M7 Multi-Document Temporal Corpus Foundation**：在 M6 稳定 Evidence 与
检索评测契约基础上，冻结 10 份 Apple / NVIDIA 官方 filing、两条股票回购事件
链、8 条有真实 Evidence Block 的 `PROGRESSES` 关系、公司与事件链隔离的
development / held-out Split，以及可幂等执行的批量
acquire → parse → Parent-Child chunk 流程。

当前研究答案仍是固定问题 Fixture。**M7 只证明时序语料、关系、Split、标签与
批处理基础已经可审计，不宣称已经实现 Temporal RAG、产品检索、候选模型选择、
模型生成或完整 RAG**。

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
→ selected evidence folio with source, parse, chunk, index, Eval, and timeline cards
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
- BGE-M3 与 Qwen3-Embedding-0.6B 候选 Registry，最终选择状态明确为
  `PENDING_HARD_NEGATIVE_EVAL`；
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
- FastAPI 研究任务、任务快照和 Citation API；
- Pydantic → OpenAPI → TypeScript 类型生成；
- 三栏 Research Workbench；
- Claim 与 Evidence Panel 联动、来源 Hash、Parser、Context Units、Index
  Publication、Eval Foundation 与可切换公司时间线审计卡；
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
Candidate selection:       PENDING_HARD_NEGATIVE_EVAL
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

M7 deliberately records:

```text
MODEL_SELECTION_NOT_RUN
ADVERSARIAL_SPLIT_DEFERRED
temporalRagAvailable = false
productRetrievalAvailable = false
```

NVIDIA held-out labels are frozen evaluation inputs. They must not be used to tune
prompts, ChunkConfig, retrieval weights, thresholds, or candidate-selection policy.

## Explicit M7 boundary

当前没有实现：

- MinerU、OCR、Docling、VLM、Parser Router 或表格重建；
- 页图、表格/图片 Artifact 物化；
- 经过金融 Hard Negative Eval 选定并锁定 Revision 的生产 Embedding；
- BGE-M3、Qwen3-Embedding、Torch、Transformers 或 GPU 推理运行时；
- BGE-M3 或 Qwen3-Embedding 的 Revision/Tokenizer 锁定与实测对比；
- 第三家隔离公司或 Adversarial Dataset；
- 真实 correction filing，以及 `CORRECTS`、`SUPERSEDES`、`CANCELS` 关系；
- 精确生产模型 Tokenizer；
- Semantic Chunking、RAPTOR、Late Chunking 或模型生成摘要；
- 面向用户的 BM25、Dense、Hybrid Retrieval、RRF 或 Reranker；
- As-Of 查询改写、时序过滤、关系扩展、Context Compiler 或 Temporal RAG；
- 可用于生产模型选择或公开项目说明的 Recall、MRR、NDCG 质量结论；
- 答案质量、Citation 质量或检索延迟结论；
- PostgreSQL 文档/摄入任务持久化；
- Worker Job、队列或 SSE；
- LLM 或其他模型调用；
- PDF.js、页码跳转或 Bounding Box 高亮；
- 解析失败历史或 Worker Job 的 PostgreSQL 持久化；
- Agent 或多模态分析。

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

## Run the M7 workbench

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

Run the prefilled question, select the `E1 / PDF 22` citation, and inspect the
server-resolved evidence folio. When local acquisition, parsing, and chunking have
completed and M5 artifacts are available, the folio shows the immutable source record,
exact DocumentIR parser contract, Parent-Child Context Units, gated Fixture Embedding,
SmartCN/HNSW Mapping, indexed Child count, Alias state, stable Gold Dataset, lexical
smoke metrics, language calibration, and candidate-selection boundary. The M7
Temporal Corpus card additionally exposes the Apple/NVIDIA company-isolated split,
filing timeline, `PROGRESSES` edges, relation Evidence markers, verified batch state,
and the explicit no-model/no-Temporal-RAG boundary.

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
GET  /api/v1/corpora/temporal/foundation
POST /api/v1/research/tasks
GET  /api/v1/research/tasks/{task_id}
GET  /api/v1/citations/{citation_id}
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

docker compose config --quiet
docker compose build web api worker elasticsearch
```

Or:

```powershell
.\scripts\check.ps1
```

## Next milestone

The next model-selection slice crosses an intentionally gated large-dependency
boundary. It must not begin until Torch/Transformers/model-weight installation is
explicitly approved:

```text
explicitly approve the candidate-model runtime boundary
→ pin BGE-M3 and Qwen3 model/tokenizer revisions
→ freeze an experiment config against the unchanged M7 corpus
→ tune only on Apple development cases
→ compare once on frozen NVIDIA held-out cases
→ publish Recall / MRR / NDCG and failure slices with non-claimable gates
→ approve one production EmbeddingConfig only if the acceptance gate passes
→ rebuild production EmbeddingSets and immutable physical indexes
```

A third isolated company/event chain is still required before claiming an
adversarial split. Product BM25/Dense/Hybrid Retrieval, RRF, reranking, Temporal RAG,
and generated answers remain after measured model selection rather than being
inferred from Fixture vectors or corpus readiness.
