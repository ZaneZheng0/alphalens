# AlphaLens

AlphaLens 是一个面向上市公司事件研究的证据分析工作台。本仓库当前处于 **M0 Bootstrap** 阶段，只包含工程骨架、开发工具链和基础健康检查，不包含 RAG 业务功能。

## Source of truth

- 产品与技术方案：`AlphaLens_PRD_v2.0.md`
- Development workflow：`AGENTS.md`
- 当前状态：`docs/STATUS.md`
- 架构决策：`docs/adr/`

## Repository

```text
apps/web                              React/Vite
services/api                          FastAPI
services/worker                       Python worker
packages/python/alphalens-core        Shared Python package
packages/python/alphalens-eval        Eval package
packages/typescript/api-client        TypeScript API client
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

## Development

Web:

```powershell
pnpm dev:web
```

API:

```powershell
uv run uvicorn alphalens_api.main:app --app-dir services/api/src --reload
```

Worker:

```powershell
uv run python -m alphalens_worker
```

Infrastructure:

```powershell
docker compose up -d postgres elasticsearch minio
```

Full stack:

```powershell
docker compose up --build
```

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest

docker compose config
```

Or:

```powershell
.\scripts\check.ps1
```

## M0 boundary

M0 does not implement:

- document ingestion;
- PDF parsing;
- chunking;
- embedding or retrieval;
- agent tools;
- model providers;
- temporal RAG;
- multimodal analysis.
