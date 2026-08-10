# AlphaLens

<p align="center">
  <strong>Evidence-first financial event research RAG workbench</strong><br />
  面向上市公司事件研究的可验证、可评测、可追溯 RAG 全链路原型
</p>

<p align="center">
  <img alt="CI" src="https://github.com/ZaneZheng0/alphalens/actions/workflows/ci.yml/badge.svg" />
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white" />
  <img alt="React 19" src="https://img.shields.io/badge/React-19-149ECA?logo=react&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Pydantic-009688?logo=fastapi&logoColor=white" />
  <img alt="Docker Compose" src="https://img.shields.io/badge/Deployment-Docker_Compose-2496ED?logo=docker&logoColor=white" />
</p>

AlphaLens 不是“上传 PDF 后聊天”的演示，而是围绕金融事件研究构建的一条完整
证据链：从公开 Filing 的不可变身份、结构化解析和混合检索，到时序更正、有限
Agent、服务端 Citation 校验、PDF 定位、行情分析、评测和运维操作。

> [!NOTE]
> 项目定位是公开数据上的本地可运行原型，不是投资建议、真实交易系统或生产级
> 研究平台。

## 项目概览

| 领域 | 已实现能力 |
|---|---|
| Evidence | 官方公开来源、SHA-256 身份、DocumentIR、页码/BBox、不可变 Artifact |
| Retrieval | Elasticsearch SmartCN BM25 + Qwen Dense + 应用层 RRF + Parent/Child Context |
| Temporal | As-Of 过滤、current/prior 语义、字段级 `CORRECTS` / `SUPPLEMENTS`、冲突拒绝 |
| Agent | 单状态机、4 个 Typed Tools、调用上限、Durable Task/Job、取消与恢复 |
| Product | React 双语工作台、PDF.js Citation、时间线、行情图、Eval 与 Operations |
| Validation | 结构化答案、Citation/Numeric/Temporal 服务端校验、Bad Case 与安全门禁 |

```text
公开来源与不可变身份
→ DocumentIR 与结构感知 Parent-Child
→ BM25 + Qwen Dense + RRF
→ As-Of / 字段级更正
→ 有限 Agent + 只读行情 SQL + 确定性计算
→ 结构化答案与服务端 Citation
→ PDF.js / 时间线 / 行情图 / Eval / Operations
```

### A / B / D 核心增长路径

- **A — Correction-aware Temporal RAG**：保留原始、修订和后续文档，通过字段级
  关系解析有效值；发生冲突时拒绝静默合并。
- **B — Bounded Agentic RAG**：使用一个显式状态机和受限 Typed Tools；任务状态、
  尝试、事件、租约、重试与 SSE 回放均可追踪。
- **D — Selective Multimodal Evidence**：坚持 text-first，仅在命中图表/表格页时进入
  受限视觉路径；未通过 Cell 验证的数字不会进入最终答案。

## 快速启动

要求：Node.js 24+、pnpm 11+、Python 3.13、uv、Docker Desktop / Compose。

```powershell
pnpm install --frozen-lockfile
uv sync --frozen --all-packages
Copy-Item .env.example .env
docker compose up -d --build migrate api worker web
docker compose ps
```

本地入口：

- Web：`http://127.0.0.1:4173`
- API readiness：`http://127.0.0.1:8000/api/v1/health/ready`
- OpenAPI：`http://127.0.0.1:8000/api/v1/docs`

Admin 密码和 Session Signing Key 只应写入被忽略的 `.env`。完整构建顺序、数据
准备和故障恢复见 [Setup and troubleshooting](docs/delivery/SETUP-AND-TROUBLESHOOTING.md)。

## 系统架构

```mermaid
flowchart LR
    UI["React / TypeScript Workbench"] -->|"REST + SSE"| API["FastAPI modular monolith"]
    API --> PG[("PostgreSQL")]
    API --> ES[("Elasticsearch")]
    API --> OBJ[("MinIO / immutable local artifacts")]
    WK["Independent Python Worker"] -->|"lease / heartbeat / events"| PG
    WK --> ES
    WK --> OBJ
    CLI["Explicit typed operations CLI"] --> PG
    CLI --> ES
```

部署单元是 Docker Compose，应用形态是模块化单体加独立 Worker。项目没有引入
GraphRAG、多 Agent 编排、任意代码/网络工具、微服务、Kubernetes 或事件总线集群。

详细设计：

- [System architecture](docs/architecture/AlphaLens-system-architecture.md)
- [Architecture decisions](docs/adr/)

### 运行时链路

1. Web 提交自然语言问题和结构化 QueryBundle。
2. API 原子创建 Task、初始 Event 和待租赁 Job。
3. Worker 先解析路由与 As-Of 范围，再加载检索或模型资源。
4. BM25 与 Qwen Dense 独立召回，应用层 RRF 融合并记录贡献来源。
5. Context Compiler 通过 Child 排序和有界 Parent/邻居扩展构建 ContextPack。
6. Agent 最多调用 4 次文档、Artifact、只读行情和确定性计算工具。
7. Answer Provider 仅输出结构化 Sections、Claims 和白名单 Evidence IDs。
8. Citation、Numeric、Temporal Validators 失败关闭，再由服务端映射真实定位信息。
9. Worker 写入原子的 `answer.completed` Event，浏览器按序回放 SSE 状态。

模型不能直接生成可信 URL、页码、BBox、Quote、计算记录、SQL 或操作命令。

## 已验证发布证据

公开版本于 **2026-08-10** 完成仓库、CI、文档和匿名访问复核。

| Evidence | Verified result |
|---|---:|
| Final corpus | 11 companies / 123 immutable documents / 31 event chains |
| Context units | 21,160 Parent / 58,269 Child |
| Final Retrieval | 159 Evidence-bearing Cases; RRF Recall@10 `0.952830` |
| Eligible final-test Retrieval | 15 Cases; RRF Recall@10 `0.966667` |
| Unified Eval | `190 / 200` PASS; 10 retained Bad Cases |
| Recovery / Security | `7 / 7` probes; `14 / 14` fixed security Cases |
| Automated tests | 23 frontend files / 82 tests; 409 Python tests |
| Production / SLA | `false` / `false` |

当前能力边界保持：

```text
production_approved=false
production_sla_claimed=false
reranker_enabled=false
real_answer_model_executed=false
real_vlm_executed=false
runtime_agent_network_access=false
```

已知差距没有被总体指标掩盖：

- `final_temporal_version_final_test_001` 的 Recall@10 为 `0.5`；
- 本机 Hybrid Retrieval P95 为 `4255.665 ms`，高于最初 `800 ms` 开发目标；
- M11 的正式结果是 `NO_RERANKER_PASSED`，运行链继续使用 RRF；
- Vite 大 Chunk 和第三方 Starlette TestClient 弃用提示仍是非阻塞维护项。

## 数据与评测边界

| Split | Companies | Documents | Cases |
|---|---:|---:|---:|
| development | 5 | 60 | 120 |
| held-out | 3 | 36 | 40 |
| final-test | 2 | 24 | 20 |
| adversarial | 1 | 3 | 20 |

Final-test 按公司和事件链隔离，不进入 Smoke、模型选择、消融、阈值或检索调参。

> [!IMPORTANT]
> Sealed Final Holdback 已于 **2026-08-08** 执行一次。不要再次运行 Final writer；
> 已接受版本只执行只读验证。新实验必须使用新的版本化身份。

详细结果与身份记录：

- [M22 final retrieval](docs/eval/M22-final-retrieval.md)
- [M22 unified acceptance](docs/eval/M22-unified-acceptance.md)
- [M23 final delivery](docs/eval/M23-final-delivery.md)
- [Final acceptance matrix](docs/delivery/FINAL-ACCEPTANCE-MATRIX.md)

## 技术栈

| Area | Stack |
|---|---|
| Web | React 19, TypeScript, Vite, React Router, TanStack Query, Zustand, PDF.js, ECharts |
| API | Python 3.13, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Worker | 独立 Python Worker、PostgreSQL leased Jobs |
| Retrieval | Elasticsearch 8.19, SmartCN, cosine dense vector / HNSW, application RRF |
| Embedding | pinned Qwen3-Embedding-0.6B QInt8 ONNX CPU |
| Data | PostgreSQL, MinIO / local immutable artifacts |
| Contracts | OpenAPI → generated TypeScript declarations |
| Deployment | Docker Compose |

<details>
<summary><strong>Repository layout</strong></summary>

```text
apps/web                              React/Vite product UI
services/api                          FastAPI modular monolith
services/worker                       independent leased Worker
packages/python/alphalens-core        shared document/domain contracts
packages/python/alphalens-eval        immutable Eval/report contracts
packages/typescript/api-client        OpenAPI and generated TypeScript
configs                               versioned runtime policies
data/manifests                        public-source manifests
data/corpora                          corpus and index identity reports
data/eval                             Gold Dataset and immutable Eval reports
docs/adr                              architecture decisions
docs/architecture                     system and sequence diagrams
docs/delivery                         setup, design review and acceptance
docs/eval                             milestone acceptance reports
scripts                               build and validation entry points
infra                                 Docker and PostgreSQL migrations
```

</details>

## 工程验证

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
docker compose config --quiet
```

`data/raw`、原始文档和模型向量不会进入 Git。全新公开克隆缺少本地缓存时，4 个
标记为 `local_artifacts` 的集成测试会给出明确原因并跳过；缓存存在时它们正常执行
并参与完整门禁。

## 项目文档

- [Product and technical PRD](docs/product/AlphaLens-PRD.md)
- [Implementation status](docs/STATUS.md)
- [Five-minute demo plan](docs/delivery/DEMO-SCRIPT-AND-VIDEO-PLAN.md)
- [Engineering case study](docs/delivery/ENGINEERING-CASE-STUDY.md)
- [Technical design Q&A](docs/delivery/TECHNICAL-DESIGN-QA.md)
- [Capability and non-claim ledger](docs/delivery/CAPABILITY-AND-NON-CLAIM-LEDGER.md)
- [Contributing guide](CONTRIBUTING.md)
- [Security policy](SECURITY.md)

## 明确边界

- 公开数据原型，不提供投资建议或交易动作；
- deterministic/offline Answer Provider，不声明真实 Answer LLM 质量；
- deterministic visual acceptance adapter，不声明真实 VLM 质量；
- 使用提交到仓库的行情快照，不声明实时行情能力；
- 性能证据仅适用于本地单节点，不声明生产 SLA；
- 本地签名 Admin Session，不等同于企业 IAM；
- 不提供任意 SQL、Python、Shell、浏览器、文件系统或网络工具；
- Job 是 at-least-once + 幂等，不声明 exactly-once；
- viewer PDF 可能是确定性投影，不等同于 SEC 官方 PDF；
- 不声明 RAG 能消除幻觉或自动完成完整金融研究。
