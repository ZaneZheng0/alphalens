# AlphaLens

AlphaLens 是一个面向上市公司事件研究的证据分析工作台。仓库当前完成
**M2 Reproducible Document Foundation**：在 M1 结构化回答与
Claim-Level Citation 链路之下，增加版本化 Manifest、受控 PDF 摄入、
SHA-256 校验、不可变对象存储和支持单 Range 的 Document Content API。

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
→ selected evidence folio with snapshot availability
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
- FastAPI 研究任务、任务快照和 Citation API；
- Pydantic → OpenAPI → TypeScript 类型生成；
- 三栏 Research Workbench；
- Claim 与 Evidence Panel 联动、来源 Hash 与快照状态；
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

源 PDF 不提交到仓库。只有显式执行摄入命令时，Worker 才会下载并验证它；
本地文件写入 Git 已忽略的 `data/raw/`，Compose 默认写入 MinIO。

## Explicit M2 boundary

当前没有实现：

- PDF 解析、OCR、DocumentIR、页图或 BBox；
- Chunking、Embedding 或 Elasticsearch 检索；
- BM25、Dense、RRF 或 Reranker；
- PostgreSQL 文档/摄入任务持久化；
- Worker Job、队列或 SSE；
- LLM 或其他模型调用；
- PDF.js、页码跳转或 Bounding Box 高亮；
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
services/worker                       Worker shell and controlled ingestion CLI
packages/python/alphalens-core        Manifest and object-store primitives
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

## Run the M2 slice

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

Run the prefilled question, select the `E1 / PDF 21` citation, and inspect the
server-resolved evidence folio. When local acquisition has completed, the folio also
offers the AlphaLens snapshot URL.

## Docker Compose and MinIO

Compose uses MinIO for document objects by default:

```powershell
docker compose up -d --build --wait
docker compose run --rm --no-deps worker `
  uv run --no-sync python -m alphalens_worker.ingestion `
  --manifest apple-2024-10k.fixture.json
```

Downloaded objects remain runtime data and are not baked into the image.

## API

```text
GET  /api/v1/health/live
GET  /api/v1/health/ready
GET  /api/v1/documents/{document_id}
GET  /api/v1/documents/{document_id}/content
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

The next slice should preserve the immutable source identity while adding deterministic
PDF preflight and DocumentIR:

```text
validated source PDF
→ page count and page-label preflight
→ parser version
→ page/block DocumentIR
→ parse quality and failure state
→ Citation locator regression checks
```

Do not add embeddings or retrieval until page identity and parser output are
reproducible.
