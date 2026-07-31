# AlphaLens

AlphaLens 是一个面向上市公司事件研究的证据分析工作台。仓库当前完成
**M4 Deterministic Parent-Child Context Units**：在 M3 规范 DocumentIR 之上，
增加保守页眉页脚过滤、结构感知 Parent、页内 Child、长 Source Span 递归兜底、
强制拆分专用 Overlap、确定性 Contextual Prefix 和内容寻址 ChunkSet。

当前仍是固定研究问题，**不宣称已经实现检索、模型生成或完整 RAG**。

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
→ selected evidence folio with source, parse, and chunk audit cards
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
- FastAPI 研究任务、任务快照和 Citation API；
- Pydantic → OpenAPI → TypeScript 类型生成；
- 三栏 Research Workbench；
- Claim 与 Evidence Panel 联动、来源 Hash、Parser 与 Context Units 审计卡；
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

源 PDF、派生 DocumentIR 和 ChunkSet 都不提交到仓库。只有显式执行 Worker
命令时才会下载、解析或切分；本地文件写入 Git 已忽略的 `data/raw/`，
Compose 默认写入 MinIO。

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

## Explicit M4 boundary

当前没有实现：

- MinerU、OCR、Docling、VLM、Parser Router 或表格重建；
- 页图、表格/图片 Artifact 物化；
- 精确模型 Tokenizer、Embedding 或 Elasticsearch 索引；
- Semantic Chunking、RAPTOR、Late Chunking 或模型生成摘要；
- BM25、Dense、RRF 或 Reranker；
- PostgreSQL 文档/摄入任务持久化；
- Worker Job、队列或 SSE；
- LLM 或其他模型调用；
- PDF.js、页码跳转或 Bounding Box 高亮；
- 解析失败历史或 Worker Job 的 PostgreSQL 持久化；
- 时序版本 RAG、Agent 或多模态分析。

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
services/api                          FastAPI and M1 fixture service
services/worker                       Controlled ingestion, parsing, and chunking CLIs
packages/python/alphalens-core        Manifest, DocumentIR, ChunkSet, and storage primitives
packages/python/alphalens-eval        Evaluation package
packages/typescript/api-client        Generated OpenAPI client
data/manifests                        Public-source provenance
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

## Run the M4 slice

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
completed, the folio shows the immutable source record, exact DocumentIR parser contract,
and the Parent-Child Context Units contract.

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

docker compose config --quiet
docker compose build web api worker
```

Or:

```powershell
.\scripts\check.ps1
```

## Next milestone

The next slice should consume only canonical Children and add an explicitly versioned
Embedding and Elasticsearch indexing contract:

```text
ChunkSet Hash
→ measured embedding-model selection
→ model-specific tokenizer/config version
→ deterministic embedding cache identity
→ versioned Elasticsearch mapping and alias
→ index integrity and rebuild checks
```

Hybrid retrieval, RRF, reranking, and retrieval-quality claims should remain a later
Gold Dataset-backed slice rather than being mixed into index construction.
