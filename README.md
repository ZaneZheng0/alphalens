# AlphaLens

AlphaLens 是一个面向上市公司事件研究的证据分析工作台。仓库当前完成
**M1 Deterministic Fixture Vertical Slice**：浏览器可以通过真实 FastAPI 和
生成式 TypeScript Client 提交一个固定研究问题，获得结构化 ResearchAnswer，
并检查 Claim-Level Citation 对应的公开文件、页码和原文摘录。

M1 只验证产品契约，**不宣称已经实现 RAG**。

## Source of truth

- 产品与技术方案：`AlphaLens_PRD_v2.0.md`
- Development workflow：`AGENTS.md`
- 当前状态：`docs/STATUS.md`
- 架构决策：`docs/adr/`
- 执行计划：`docs/plans/`

## M1 implemented

```text
React Research Workbench
→ POST /api/v1/research/tasks
→ deterministic Apple 2024 Form 10-K fixture
→ GET completed Task Snapshot
→ structured ResearchAnswer and Claim
→ GET server-owned Citation metadata
→ selected evidence folio
```

已经实现：

- 固定公开文档 Fixture 与版本化来源 Manifest；
- FastAPI 研究任务、任务快照和 Citation API；
- Pydantic → OpenAPI → TypeScript 类型生成；
- 三栏 Research Workbench；
- Claim 与 Evidence Panel 联动；
- 加载、错误、空状态和 Fixture 边界提示；
- 桌面端与移动端响应式布局；
- API、前端交互和 Contract Drift 测试。

## Fixture

- Company：Apple Inc. (`AAPL`)
- Document：Apple Inc. 2024 Form 10-K
- Supported question：

```text
苹果在 2024 财年年报中披露的 2024 年 5 月新增股票回购授权额度是多少？
```

- Provenance：`data/manifests/apple-2024-10k.fixture.json`
- Source：Apple Investor Relations filing PDF

源 PDF 只通过官方地址访问，没有下载或提交到仓库。

## Explicit M1 boundary

M1 没有实现：

- PDF 下载、解析、OCR 或 DocumentIR；
- Chunking、Embedding 或 Elasticsearch 检索；
- BM25、Dense、RRF 或 Reranker；
- PostgreSQL Task 持久化；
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
services/worker                       Independent Python worker shell
packages/python/alphalens-core        Shared Python package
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

## Run the M1 slice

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
server-resolved evidence folio.

## API

```text
GET  /api/v1/health/live
GET  /api/v1/health/ready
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

The next slice should replace the hard-coded source projection with one versioned,
locally reproducible document foundation:

```text
Manifest
→ controlled source acquisition
→ SHA-256 and immutable snapshot
→ document metadata
→ object storage adapter
→ existing ResearchAnswer/Citation contract
```

Do not add embeddings or retrieval until document identity, provenance, and content
access are reproducible.
