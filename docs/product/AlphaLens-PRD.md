# AlphaLens 产品需求与技术方案文档（PRD v2.0）

> 产品名称：AlphaLens
> 产品定位：上市公司事件研究与证据分析工作台
> 技术定位：面向量化投研的多源时序 Agentic RAG 研究助手
> 文档版本：v2.0
> 文档日期：2026-07-30
> 文档状态：技术方案确认稿
> 项目类型：公开数据驱动的个人 AI 全栈研究原型
> 核心范围：时序与版本 RAG（A）+ 有边界 Agentic RAG（B）+ 选择性多模态（D）

---

# 文档导航

| 范围 | 章节 |
|---|---|
| 产品定义 | 1～7：目的、摘要、背景、目标、非目标、用户、原则 |
| 产品范围与交互 | 8～13：数据范围、信息架构、流程、功能、前端交互和组件 |
| 领域模型与质量 | 14～21：数据模型、能力边界、非功能需求、指标、Eval、验收、计划 |
| 技术基线 | 22～36：依赖、架构、数据摄入、解析、Chunk、检索、Agent、时序、模型、Prompt、验证 |
| 工程实现 | 37～45：API、SSE、Worker、前端、缓存、性能、安全、可观测性、CI/CD、部署 |
| 执行与交付 | 46～56：开发计划、验收矩阵、消融、风险、技术评审、公开摘要、边界、ADR、术语和版本 |

---

# 1. 文档目的

本文档在 PRD v1.0 的场景和功能定义基础上，进一步收口 AlphaLens 的产品需求、技术选型、工程边界、评测方法和产品演示与技术评审方案，用于指导：

- 产品场景；
- 目标用户；
- 产品边界；
- 核心功能；
- 前端交互；
- RAG、Agent 和多模态能力；
- 数据和技术约束；
- 验收标准；
- 开发阶段；
- 项目演示方式；
- 数据摄入、解析、检索、Agent、生成和验证链路；
- 前后端接口、SSE、任务状态和可观测性；
- 技术消融实验与项目真实性证明。

本文档优先保证：

1. 场景容易向技术评审者解释；
2. 功能范围能够由个人完成；
3. 前端具有明显的 AI 产品特色；
4. 后端和 RAG 链路可以深入追问；
5. 项目指标能够真实评测；
6. 不虚构公司生产环境、用户规模和业务收益。

本文档同时承担以下职责：

1. **产品需求文档**：描述用户、场景、流程、功能、优先级和验收标准；
2. **技术方案基线**：记录已经确认的架构、模型、检索和工程选型；
3. **开发执行清单**：用于拆解模块、迭代和验收；
4. **公开事实来源**：README、项目说明和技术评审回答只能引用真实实现和真实实验结果。

本文档不等同于生产级金融系统设计，不包含真实投资决策、交易执行、企业权限治理和超大规模基础设施方案。

---

# 2. 产品摘要

## 2.1 一句话介绍

> AlphaLens 是一个面向上市公司事件研究的 AI 工作台。用户输入公司事件问题后，系统会从公告、财报和结构化行情数据中寻找最新有效证据，识别更正公告，调用数据工具完成事件计算，并通过事件时间线、行情图表和 PDF 原文引用展示结果。

## 2.2 核心示例

用户输入：

> 找到 A 公司最近一次回购公告，说明回购原因，检查后续是否有更正，并计算公告发布后五个交易日相对行业指数的收益表现。

系统执行：

```text
识别公司和事件
→ 检索回购公告
→ 检查补充或更正公告
→ 判断最新有效版本
→ 提取股票代码和公告日期
→ 查询股票及行业指数行情
→ 计算事件窗口收益
→ 生成结论
→ 绑定公告、表格和计算依据
```

系统输出：

- 事件摘要；
- 回购原因；
- 原公告和更正公告时间线；
- 当前有效版本；
- 事件窗口行情图；
- 累计收益和超额收益；
- PDF 原文和页码；
- Agent 工具调用记录；
- 证据不足或数据冲突提示。

---

# 3. 产品背景

上市公司事件研究通常涉及：

- 交易所公告；
- 年报和季报；
- 更正或补充公告；
- 公开研究资料；
- 股票行情；
- 行业指数；
- 财务指标；
- 表格和图表。

传统研究流程存在以下问题：

## 3.1 信息来源分散

研究人员需要在多个网站、文件夹、PDF 和数据库之间反复切换。

## 3.2 文档存在时间和版本关系

同一事项可能存在：

- 原始公告；
- 补充公告；
- 更正公告；
- 进展公告；
- 不同报告期数据；
- 新旧统计口径。

只按文本相似度检索，容易引用旧数据或错误报告期。

## 3.3 文档理解和数值计算混合

“为什么回购”需要理解公告文本；“回购后五日收益”需要查询行情并使用确定性公式计算。

## 3.4 财务文档具有多模态特征

关键信息可能存在于：

- PDF 表格；
- 柱状图；
- 饼图；
- 扫描页；
- 复杂多栏页面；
- 附件图片。

## 3.5 回答缺少证据难以使用

金融场景中的回答应当明确展示：

- 来源；
- 发布时间；
- 报告期；
- 页码；
- 原文；
- 计算方法；
- 数据范围；
- 冲突和限制。

---

# 4. 产品目标

## 4.1 用户目标

帮助用户：

1. 快速找到上市公司事件相关文档；
2. 区分原公告、补充公告和更正公告；
3. 获取可定位到页码的原文证据；
4. 完成公告事件与行情数据的联合分析；
5. 查看财报中的表格和图表信息；
6. 理解系统检索和工具调用过程；
7. 判断回答是否具有足够证据。

## 4.2 项目展示目标

通过项目证明：

- React/Vite 与 TypeScript 工程能力；
- 流式 Agent UI 设计；
- PDF 和复杂数据可视化能力；
- Python/FastAPI 后端能力；
- 混合检索和 Reranker 设计；
- 时序与版本 RAG；
- 有边界的 Agentic RAG；
- 选择性多模态处理；
- SQL/Python 工具调用；
- RAG Eval 和可观测性。

## 4.3 成功标准

产品层面：

- 用户能够在一个页面完成事件研究；
- 每个关键结论可以定位到原始来源；
- 原公告和更正公告能够被清晰区分；
- 文档与行情计算结果能够统一展示；
- Agent 执行过程可审计但不暴露模型内部思维链。

技术层面：

- 混合检索优于纯向量基线；
- 系统能够识别目标报告期和文档版本；
- SQL 和计算工具调用稳定；
- 多模态只在必要页面触发；
- 具备可复现的离线评测。

---

# 5. 非目标

MVP 不提供：

- 自动选股；
- 投资建议；
- 未来收益预测；
- 自动交易；
- 实时交易系统；
- 开放互联网无限搜索；
- 任意 SQL 执行；
- 多 Agent 协作；
- 完整 GraphRAG；
- 长期自主运行的 Deep Research；
- 全量 PDF 视觉索引；
- 模型训练或微调；
- 公司机密文档接入；
- 企业级多租户管理；
- 完整移动端适配；
- 社交、评论和多人协作。

---

# 6. 目标用户

## 6.1 主要用户：量化/投研研究员

特点：

- 需要快速确认公司事件；
- 关注文档时效和数据准确性；
- 需要原文证据；
- 经常进行事件窗口计算；
- 需要跨公告和财报比较。

主要任务：

- 查询公司公告；
- 分析事件原因；
- 检查后续更正；
- 查看财务表格和图表；
- 计算事件影响。

## 6.2 次要用户：系统开发者

特点：

- 需要查看 RAG 链路；
- 需要定位错误；
- 需要比较不同检索策略；
- 需要运行和查看评测。

主要任务：

- 查看 Query Parser；
- 查看 BM25/Dense 结果；
- 查看 RRF/Reranker；
- 查看 Agent 工具调用；
- 查看延迟和成本；
- 定位 Bad Case。

## 6.3 MVP 用户假设

- 单用户或本地演示；
- 不实现复杂账号系统；
- 数据全部来自公开来源；
- 用户具备基本金融概念；
- 产品用于信息研究，不用于投资决策。

---

# 7. 产品原则

## 7.1 证据优先

关键结论必须绑定：

- 文档；
- 页码；
- 原文；
- 数据来源；
- 计算过程。

## 7.2 最新有效信息优先

系统应识别：

- 发布时间；
- 报告期；
- 更正关系；
- 当前有效版本。

## 7.3 确定性计算优先

收益率、同比和聚合计算使用 SQL/Python，而不是让大模型直接心算。

## 7.4 简单问题不走复杂 Agent

事实问题直接检索回答；只有文档与工具联合任务才进入 Agent 状态机。

## 7.5 文本优先，多模态按需触发

普通正文走文本 RAG；表格、图表、扫描件或低质量页面才调用多模态能力。

## 7.6 展示可审计操作，不展示内部思维链

前端展示：

- 路由结果；
- 检索步骤；
- 工具调用；
- 执行耗时；
- 公开的处理说明。

不展示模型隐藏推理或完整 Chain of Thought。

---

# 8. 产品范围

## 8.1 数据范围

P0 使用公开数据构建可重复的离线研究语料，初始范围：

| 数据项 | 范围 |
|---|---|
| 公司数量 | 8～12 家 |
| 行业数量 | 3 个 |
| 年报范围 | 2022～2025 年 |
| 公告范围 | 2024-01-01～2026-06-30 |
| 文档数量 | 100～180 份 |
| 回购事件链 | 20～40 条 |
| 文档类型 | 年报、回购公告、回购进展、补充公告、更正公告 |
| 事件类型 | 回购为主，更正公告为必须 |
| 结构化数据 | 日线行情、交易日历、行业指数、基础财务指标 |
| 多模态 | 表格、柱状图、折线图、饼图、扫描页 |

数据原则：

- 文档优先来自巨潮资讯和交易所公开披露；
- 行情主数据源使用 Tushare，AKShare 作为离线补充；
- 在线 Agent 只查询已经落地到 PostgreSQL/Parquet 的行情快照；
- 不在用户研究任务中实时请求外部行情 API；
- 使用 Manifest 驱动半自动摄入；
- 保存原始 PDF、来源地址、下载时间、内容哈希和解析版本；
- README 和公开项目说明 只能填写实际处理规模。

项目允许在开发初期使用 2 家公司、10～20 份文档构建垂直切片，但最终演示集必须至少覆盖：

- 一条完整回购事件链；
- 一条存在字段级更正的事件链；
- 一个需要行情计算的问题；
- 一个需要表格或图表证据的问题；
- 一个应当拒答或部分回答的问题。

## 8.2 P0 事件类型

- 股票回购；
- 回购进展；
- 补充公告；
- 更正公告。

## 8.3 P1 事件类型

- 业绩预告；
- 分红；
- 重大合同；
- 股东增减持。

## 8.4 P2 事件类型

- 并购；
- 监管处罚；
- 诉讼；
- 行业政策影响。

---

# 9. 信息架构

## 9.1 页面结构

```text
/                         首页/研究工作台
/research/:taskId         研究任务详情
/documents                文档管理
/evaluation               Eval Dashboard
/debug/:traceId           RAG Debug
/settings                 模型和检索配置（开发模式）
```

## 9.2 工作台布局

```text
┌──────────────────────────────────────────────────────────────────┐
│ Logo / 公司筛选 / 时间范围 / 事件类型 / 研究问题 / 开始研究       │
├─────────────────┬────────────────────────┬───────────────────────┤
│ 事件时间线       │ 研究结论与行情分析      │ 证据与 PDF Viewer     │
│                 │                        │                       │
│ 原公告           │ 事件摘要               │ 原文高亮               │
│ 更正公告         │ 回购原因               │ 表格/图表               │
│ 进展公告         │ 收益与超额收益          │ 页码/发布日期            │
│ 财报披露         │ 风险与限制             │ 新旧文档对比             │
├─────────────────┴────────────────────────┴───────────────────────┤
│ Agent Execution / Retrieval Debug / Tool Trace / Latency         │
└──────────────────────────────────────────────────────────────────┘
```

## 9.3 三种产品模式

### 用户模式

用于正常研究和项目演示。

### Debug 模式

用于查看检索、排序、Agent 和错误。

### Eval 模式

用于运行评测、比较实验和查看 Bad Case。

---

# 10. 核心用户流程

## 10.1 事件研究流程

```mermaid
flowchart TD
    A["输入公司事件问题"] --> B["解析公司、事件和时间"]
    B --> C{"选择路由"}
    C -->|文本事实| D["Hybrid RAG"]
    C -->|时序问题| E["Temporal Filter + Hybrid RAG"]
    C -->|文档+计算| F["Agentic Workflow"]
    C -->|图表/扫描页| G["Selective Multimodal"]
    D --> H["证据检查"]
    E --> H
    F --> H
    G --> H
    H -->|证据充分| I["生成答案和引用"]
    H -->|证据不足| J["一次补充检索"]
    J --> H
    H -->|仍不足| K["拒答或提示限制"]
    I --> L["时间线、行情图和 PDF 展示"]
```

## 10.2 引用查看流程

```text
点击答案引用
→ 右侧打开对应 PDF
→ 跳转页码
→ 高亮原文区域
→ 展示章节、发布日期和版本状态
→ 可查看上下文或并排比较更正公告
```

## 10.3 Agent 工具调用流程

```text
问题解析
→ search_documents
→ 提取股票代码/事件日期
→ query_market_data
→ calculate_event_return
→ 校验工具结果
→ 生成回答
```

---

# 11. 功能需求

## 11.1 研究问题输入

### FR-001 自然语言问题

用户可以输入中文研究问题。

验收：

- 支持多行输入；
- 支持 Enter 发送和 Shift+Enter 换行；
- 发送前校验非空；
- 支持取消执行；
- 支持重新运行。

优先级：P0

### FR-002 结构化筛选

用户可以选择：

- 公司；
- 时间范围；
- 事件类型；
- 文档类型。

验收：

- 筛选条件与自然语言问题共同提交；
- 筛选条件显示在结果页；
- Debug 模式显示最终 Metadata Filter。

优先级：P0

### FR-003 示例问题

首页展示 3～5 个示例：

- 最近一次回购公告；
- 更正公告；
- 五日收益率；
- 财报图表；
- 跨年度风险比较。

优先级：P1

---

## 11.2 Query Router

### FR-010 路由分类

系统应将查询路由至：

```text
text_rag
temporal_rag
agentic_mixed
multimodal
```

验收：

- 路由结果保存到 Trace；
- Debug 模式可查看路由和原因；
- 路由失败时降级到 text_rag；
- 路由模型超时时使用规则 fallback。

优先级：P0

### FR-011 实体和时间识别

识别：

- 公司简称；
- 公司全称；
- 股票代码；
- 相对时间；
- 绝对日期；
- 报告期；
- 事件类型。

验收：

- “最近一次”被转换成排序约束；
- “去年”转换为具体年份；
- Debug 模式显示标准化结果；
- 识别不确定时提示用户。

优先级：P0

---

## 11.3 混合检索

### FR-020 Metadata Filter

支持按以下字段过滤：

- company_code；
- publish_date；
- report_period；
- document_type；
- event_type；
- Temporal Service 解析出的 applicable_document_ids；
- 文档关系和版本状态。

优先级：P0

### FR-021 BM25 与 Dense

系统同时执行：

- BM25；
- Dense Retrieval。

验收：

- 两路结果可以单独查看；
- 支持配置 Top-K；
- 记录检索分数和耗时。

优先级：P0

### FR-022 RRF 融合

对 BM25 和 Dense 排名进行融合。

验收：

- 保存融合前后排名；
- Debug 模式能够对比；
- 参数写入实验配置。

优先级：P0

### FR-023 Reranker

对融合后的候选进行重排。

验收：

- 显示重排前后排名；
- 记录重排耗时；
- 支持关闭以运行消融实验。

优先级：P0

### FR-024 Parent-Child 扩展

召回小块后，系统可补充：

- 父章节；
- 相邻段落；
- 表格标题；
- 单位；
- 页面信息。

优先级：P0

---

## 11.4 A：时序与版本 RAG

### FR-030 事件时间线

前端按照时间展示：

- 原公告；
- 补充公告；
- 更正公告；
- 进展公告；
- 相关财报。

节点内容：

- 文档标题；
- 发布时间；
- 报告期；
- 事件类型；
- 文档在当前 As-Of 下的可用状态；
- 与其他文档的关系；
- 是否包含字段级更正；
- 关键摘要。

优先级：P0

### FR-031 版本状态

状态包括：

```text
APPLICABLE
PARTIALLY_CORRECTED
SUPERSEDED
CORRECTION
CONFLICTED
UNKNOWN
```

前端样式建议：

| 状态 | 样式 |
|---|---|
| APPLICABLE | 绿色 |
| PARTIALLY_CORRECTED | 黄色，展示更正字段 |
| SUPERSEDED | 灰色 |
| CORRECTION | 蓝色 |
| CONFLICTED | 橙色 |
| UNKNOWN | 红色或警告 |

优先级：P0

### FR-032 更正关系

系统通过 `CORRECTS/SUPERSEDES/SUPPLEMENTS/PROGRESSES/CANCELS` 保存文档关系；字段级更正使用 `CorrectionItem` 描述，不把所有更正都简化成整份文档替代。

验收：

- 能从更正公告跳转原公告；
- 能从原公告查看后续更正；
- 回答中同时展示新旧值；
- 默认使用最新明确有效的数据。

优先级：P0

### FR-033 时间冲突提示

发现不同来源或版本冲突时，系统不得静默合并。

应展示：

- 来源；
- 发布时间；
- 报告期；
- 不同值；
- 最终采用值；
- 采用理由。

优先级：P0

---

## 11.5 B：Agentic RAG

### FR-040 Agent 工具

MVP 工具限定为：

```text
search_documents
query_market_data
calculate_event_return
fetch_document_artifact
```

优先级：P0

### FR-041 Agent 步数限制

限制：

- 最多 4 次工具调用；
- 查询改写最多 1 次；
- 检索补偿最多 1 次；
- 单工具超时；
- 达到限制后停止并解释。

优先级：P0

### FR-042 Agent 执行时间线

前端展示可审计步骤：

```text
识别公司
检索公告
发现更正
提取事件日期
查询行情
计算收益
生成答案
```

每一步展示：

- 状态；
- 工具名称；
- 参数摘要；
- 输出摘要；
- 开始和结束时间；
- 耗时；
- 是否重试；
- 错误信息。

不展示模型内部完整思维链。

优先级：P0

### FR-043 Agent 取消与重试

用户可以：

- 取消整个任务；
- 重试失败步骤；
- 重新运行整个任务。

优先级：P1

### FR-044 SQL 安全

要求：

- 只读账户；
- 白名单表；
- 参数化模板；
- 行数限制；
- 查询超时；
- 禁止 DDL/DML；
- 工具日志；
- 前端参数脱敏。

优先级：P0

---

## 11.6 行情分析

### FR-050 事件窗口

支持：

- 5 日；
- 10 日；
- 20 日；
- 自定义窗口（P1）。

优先级：P0

### FR-051 行情图

展示：

- 股票价格；
- 行业指数；
- 公告日期；
- 事件窗口；
- 累计收益；
- 超额收益。

交互：

- Hover；
- 缩放；
- 时间窗口切换；
- 绝对/超额收益切换；
- 点击事件节点查看公告。

优先级：P0

### FR-052 计算说明

展示：

- 起止日期；
- 起止价格；
- 使用复权价格类型；
- 收益率公式；
- 行业指数；
- 数据缺失处理。

优先级：P0

---

## 11.7 D：选择性多模态

### FR-060 多模态触发

只有满足以下条件时触发：

- 用户明确询问图表；
- 页面为扫描件；
- OCR/文本解析质量低；
- 表格结构化结果不完整；
- 已定位页面但文本证据不足。

优先级：P0

### FR-061 表格证据

表格保存：

- Markdown/HTML；
- 表格截图；
- 表头；
- 单位；
- 页码；
- 章节；
- 原始坐标。

优先级：P0

### FR-062 图表证据卡片

展示：

- 图表截图；
- 页面；
- 图表标题；
- 图例；
- 识别结果；
- 附近正文；
- 原文入口。

优先级：P1

### FR-063 页面区域高亮

用户可以在 PDF Viewer 中查看：

- 图表区域；
- 表格区域；
- 引用 Bounding Box；
- 页面缩放后的正确坐标映射。

优先级：P1

### FR-064 多模态降级

视觉模型失败时：

1. 返回已有 OCR/文本证据；
2. 标记图表解析失败；
3. 不生成未经验证的数字；
4. 提供原始页面供用户查看。

优先级：P0

---

## 11.8 回答与引用

### FR-070 结构化回答

回答包含：

```text
事件摘要
核心结论
公告原因
事件窗口表现
当前有效版本
风险与限制
引用
```

优先级：P0

### FR-071 Claim-Level Citation

关键结论分别绑定引用，而不是只在答案末尾附文档列表。

优先级：P0

### FR-072 PDF 原文定位

点击引用后：

- 打开 PDF；
- 跳转页码；
- 高亮原文；
- 显示上下文；
- 显示文档时间和版本。

优先级：P0

### FR-073 新旧文档并排比较

原公告和更正公告可以并排查看。

支持：

- 同步页码；
- 高亮差异；
- 显示发布时间；
- 显示版本状态。

优先级：P1

### FR-074 无答案拒答

当以下条件发生时拒答或提示限制：

- 未找到相关证据；
- 目标年份不完整；
- 关键文档解析失败；
- 工具执行失败；
- 用户要求预测；
- 不同来源冲突且无法判断。

优先级：P0

---

## 11.9 Debug 模式

### FR-080 Query 解析

展示：

- 原始问题；
- 标准化问题；
- 实体；
- 股票代码；
- 时间范围；
- 事件类型；
- Route。

优先级：P0

### FR-081 Retrieval Debug

展示：

- BM25 Top-K；
- Dense Top-K；
- RRF 结果；
- Reranker 结果；
- Metadata Filter；
- Chunk 内容；
- 文档、页码和分数；
- 各阶段耗时。

优先级：P0

### FR-082 策略对比

支持切换：

```text
Dense Only
Hybrid
Hybrid + Reranker
Hybrid + Reranker + Temporal
```

优先级：P1

### FR-083 Trace 查看

通过 Trace ID 查看：

- 路由；
- 检索；
- 工具；
- 生成；
- 引用；
- 错误；
- token；
- 成本；
- 总耗时。

优先级：P0

---

## 11.10 Eval Dashboard

### FR-090 评测版本

记录：

- 数据集版本；
- Parser；
- Chunker；
- Embedding；
- Retriever；
- Reranker；
- Prompt；
- 模型；
- 运行时间。

优先级：P0

### FR-091 指标展示

展示：

- Recall@K；
- MRR；
- NDCG；
- 引用准确率；
- 无答案 F1；
- Agent 路由准确率；
- 工具成功率；
- 多模态数字准确率；
- P50/P95；
- token 和成本。

优先级：P0

### FR-092 Bad Case

支持：

- 按错误类型筛选；
- 查看 Query；
- 查看目标文档；
- 查看实际召回；
- 查看最终答案；
- 添加人工备注。

优先级：P1

---

## 11.11 文档管理

### FR-100 文档列表

展示：

- 标题；
- 公司；
- 文档类型；
- 发布时间；
- 报告期；
- 版本；
- 解析状态；
- Chunk 数量。

优先级：P1

### FR-101 文档摄入状态

状态：

```text
uploaded
parsing
cleaning
chunking
embedding
indexed
failed
```

优先级：P1

### FR-102 重新解析和索引

开发模式支持：

- 重新解析；
- 重新 Chunk；
- 重新 Embedding；
- 删除文档；
- 查看失败日志。

优先级：P2

---

# 12. 前端交互需求

## 12.1 流式事件协议

采用 REST + SSE。SSE 用于展示可审计任务状态、检索阶段、工具步骤和验证结果，不逐 Token 返回未验证的最终答案。

事件类型：

```text
task.created
task.started
route.selected
retrieval.started
retrieval.completed
tool.started
tool.completed
tool.failed
context.assembled
generation.started
validation.completed
citation.resolved
answer.completed
task.failed
task.cancelled
```

每个事件至少包含：

```json
{
  "eventId": "event_x",
  "traceId": "trace_x",
  "taskId": "task_x",
  "sequence": 17,
  "schemaVersion": "1.0",
  "type": "tool.completed",
  "timestamp": "2026-07-30T12:00:00+08:00",
  "payload": {}
}
```

## 12.2 前端状态

```text
idle
submitting
queued
planning
retrieving
calling_tool
assembling_context
generating
validating
completed
partial
failed
cancelled
```

## 12.3 断线恢复

P0 必须支持：

- 使用 `Last-Event-ID` 或任务事件游标恢复；
- 页面刷新后根据 taskId 拉取任务快照；
- 忽略重复 Sequence；
- 检测 Sequence Gap；
- 已完成工具步骤不可重复执行。

## 12.4 错误交互

错误分为：

| 类型 | 用户提示 |
|---|---|
| 检索无结果 | 未找到足够证据 |
| 工具超时 | 数据工具执行超时，可重试 |
| PDF 解析失败 | 当前文档无法完整解析 |
| 多模态失败 | 无法可靠读取图表，请查看原图 |
| SSE 断开 | 正在尝试恢复任务 |
| 系统错误 | 显示 Trace ID |

---

# 13. 前端组件

## 13.1 核心组件

```text
ResearchQueryBar
CompanySelector
DateRangeSelector
EventTypeSelector
ResearchSummary
EventTimeline
MarketEventChart
EvidencePanel
PdfEvidenceViewer
CitationChip
VersionComparison
AgentExecutionTimeline
ToolCallCard
RetrievalDebugPanel
EvaluationDashboard
BadCaseViewer
```

## 13.2 组件边界原则

- 业务组件与基础 UI 分离；
- Streaming Event 转换为统一 Store；
- PDF Viewer 与 Citation 状态解耦；
- 图表只消费标准化行情数据；
- Debug 数据不进入普通用户回答组件；
- Tool 参数在渲染前脱敏；
- 所有组件支持 loading、empty、error 状态。

## 13.3 前端技术基线

最终采用：

```text
React
TypeScript
Vite
React Router Data Mode
TanStack Query
Zustand + Pure Reducer
PDF.js
ECharts
Tailwind CSS 或项目内 Design Token
openapi-typescript/openapi-fetch
```

不采用 Next.js 的原因：

- 后端已经独立使用 FastAPI；
- 产品没有 SEO、服务端页面渲染和公开内容首屏优化需求；
- Research Workbench 高度依赖 SSE、PDF.js、ECharts 和客户端交互状态；
- Vite SPA 可以避免再引入一个 Node.js 生产后端；
- 前后端通过 OpenAPI 共享契约即可，不需要 Next.js BFF。

状态职责：

```text
TanStack Query
→ Server State：Task Snapshot、Document、Citation、Eval、配置

Zustand + Pure Reducer
→ Streaming State：SSE Event、Agent Timeline、连接状态、Sequence

URL Params
→ 公司、时间范围、事件类型、当前 Task、当前 Citation

Local State
→ PDF 缩放、面板开关、图表 Hover、临时输入
```

前端不得直接消费模型的自由 Markdown 作为业务数据，回答、Claim、Citation、Timeline 和图表均使用结构化对象。

---

# 14. 数据模型

本节定义前后端和 AI 链路共享的核心领域对象。数据库物理表可以拆分，但不能破坏这些业务语义。

## 14.1 Document

```json
{
  "documentId": "doc_x",
  "title": "A公司关于回购股份的公告",
  "companyCode": "000001",
  "documentType": "announcement",
  "eventType": "share_repurchase",
  "publishedAt": "2026-04-08T18:30:00+08:00",
  "reportPeriod": null,
  "eventDate": "2026-04-08",
  "ingestedAt": "2026-07-28T12:00:00+08:00",
  "sourceUri": "……",
  "sourceHash": "sha256:...",
  "parseStatus": "PARSED",
  "parseQuality": 0.96
}
```

Document 不直接使用 `is_latest` 表达全部版本语义，版本由 `DocumentRelation`、As-Of 和字段级 `CorrectionItem` 共同决定。

## 14.2 Chunk

```json
{
  "chunkId": "chunk_x",
  "documentId": "doc_x",
  "blockId": "block_x",
  "sectionPath": ["回购方案", "回购原因"],
  "pageNumber": 3,
  "contentType": "paragraph",
  "content": "……",
  "parentChunkId": "parent_x",
  "tokenCount": 428,
  "contextPrefixVersion": "v1",
  "bbox": {
    "coordinateSystem": "normalized_top_left",
    "rects": []
  }
}
```

## 14.3 Artifact

```json
{
  "artifactId": "artifact_x",
  "documentId": "doc_x",
  "pageIndex": 41,
  "pageNumber": 42,
  "artifactType": "table | chart | page_image",
  "title": "分地区营业收入",
  "textRepresentation": "……",
  "assetUri": "……",
  "bbox": [],
  "parseQuality": 0.82,
  "verificationStatus": "UNVERIFIED"
}
```

## 14.4 DocumentRelation

```json
{
  "relationId": "rel_x",
  "sourceDocumentId": "doc_correction",
  "targetDocumentId": "doc_original",
  "relationType": "CORRECTS",
  "effectiveAt": "2026-04-20T00:00:00+08:00",
  "evidenceBlockId": "block_x"
}
```

关系枚举：

```text
CORRECTS
SUPERSEDES
SUPPLEMENTS
PROGRESSES
CANCELS
REFERENCES
```

## 14.5 CorporateEvent

```json
{
  "eventId": "event_x",
  "companyCode": "000001",
  "eventType": "share_repurchase",
  "eventDate": "2026-04-08",
  "marketEffectiveTradeDate": "2026-04-09",
  "status": "IN_PROGRESS",
  "documentIds": ["doc_x", "doc_y"]
}
```

## 14.6 Research Task

```json
{
  "taskId": "task_x",
  "query": "……",
  "route": "agentic_mixed",
  "status": "COMPLETED",
  "traceId": "trace_x",
  "sequence": 17,
  "configFingerprint": "config_x",
  "createdAt": "timestamp",
  "completedAt": "timestamp"
}
```

## 14.7 Evidence

```json
{
  "evidenceId": "E1",
  "evidenceType": "document_text",
  "documentId": "doc_x",
  "blockId": "block_x",
  "artifactId": null,
  "publishedAt": "2026-04-08T18:30:00+08:00",
  "eventRole": "ORIGINAL",
  "versionStatus": "CURRENT",
  "pageNumber": 3,
  "content": "……"
}
```

## 14.8 Claim

```json
{
  "claimId": "claim_x",
  "text": "公司实施回购主要基于对未来发展的信心。",
  "evidenceIds": ["E1"],
  "supportStatus": "SUPPORTED"
}
```

## 14.9 Citation

```json
{
  "citationId": "citation_x",
  "claimId": "claim_x",
  "evidenceId": "E1",
  "documentId": "doc_x",
  "blockId": "block_x",
  "pageNumber": 3,
  "bbox": {
    "coordinateSystem": "normalized_top_left",
    "rects": []
  },
  "quote": "……"
}
```

Citation 由服务端根据 Evidence 映射生成，模型只输出 `evidenceIds`。

---

# 15. 后端和 AI 能力边界

## 15.1 Query Router

采用：

- 确定性规则；
- LLM 分类补充；
- 超时 fallback；
- 固定路由枚举。

不采用完全自由规划。

## 15.2 Agent

采用：

- 单 Agent；
- 状态机；
- 固定工具；
- 步数限制；
- 可观察 Trace。

不采用多 Agent。

## 15.3 多模态

采用：

- Text-first；
- 命中页面后视觉分析；
- 表格结构化优先；
- 视觉失败降级。

不采用全量页面视觉检索作为唯一索引。

## 15.4 生成

模型负责：

- 问题理解；
- Query Rewrite；
- 工具选择；
- 文本归纳；
- 风险和限制说明。

代码负责：

- SQL；
- 收益率；
- 日期；
- 排序；
- 版本状态；
- 权限；
- 输出 Schema 校验。

---

# 16. 非功能需求

## 16.1 性能

初始目标：

| 指标 | 目标 |
|---|---:|
| 请求确认与任务创建 | < 500ms |
| 首个任务状态反馈 | < 1s |
| Query Parse/Route | P95 < 500ms |
| BM25 + Dense | P95 < 800ms |
| Reranker | P95 < 1s |
| 行情查询和计算 | P95 < 500ms |
| 普通文本研究任务 | P95 < 20～30s |
| 含 VLM 复杂任务 | 最大 60s |
| PDF 已加载后的引用跳转 | < 500ms |
| 前端交互 | 不被长任务阻塞 |

以上均为开发目标。README、项目说明和技术评审中只能报告真实测量的 P50/P95。

## 16.2 可靠性

- Ingestion 任务幂等；
- 工具调用超时；
- Agent 步数限制；
- SSE 可恢复；
- 任务可取消；
- 错误包含 Trace ID；
- 文档和索引版本可追踪；
- 计算结果可复现。

## 16.3 安全

- Markdown 和 HTML 清洗；
- 不执行文档中的指令；
- PDF 和资源路径校验；
- SQL 只读；
- 工具白名单；
- 参数脱敏；
- 不展示模型内部思维链；
- P0 不开放普通用户上传，管理员摄入需要文件类型和大小限制；
- 引用资源访问检查。

## 16.4 可维护性

- Pydantic/OpenAPI 定义接口；
- 自动生成 TypeScript 类型；
- Parser、Retriever、Reranker、Model 使用适配层；
- 关键参数配置化；
- Eval 可重复运行；
- README 和 ADR 完整。

## 16.5 浏览器

MVP 支持：

- 最新两个主要版本的 Chrome；
- 最新两个主要版本的 Edge；
- 桌面端优先。

---

# 17. 指标体系

## 17.1 产品指标

- 任务完成率；
- 引用点击率；
- PDF 原文查看率；
- Agent 取消率；
- 重新运行率；
- 用户正负反馈；
- 平均研究任务耗时。

个人项目中这些指标用于本地测试，不虚构真实用户规模。

## 17.2 检索指标

- Recall@5/10；
- MRR；
- NDCG；
- 正确公司覆盖率；
- 报告期覆盖率；
- 更正公告召回率；
- 重复召回率。

## 17.3 生成和引用

- 答案正确率；
- 忠实度；
- 引用准确率；
- 引用完整率；
- 数值准确率；
- 无答案 Precision/Recall/F1；
- 冲突识别率。

## 17.4 Agent

- Route Accuracy；
- Tool Selection Accuracy；
- Tool Argument Accuracy；
- Tool Success Rate；
- Task Success Rate；
- 平均工具调用次数；
- 无效工具调用率。

## 17.5 多模态

- 页面召回率；
- 表格准确率；
- 图表数字准确率；
- 多模态调用率；
- 多模态失败降级率；
- 视觉调用成本。

## 17.6 工程指标

- P50/P95；
- SSE 断线率；
- 任务恢复成功率；
- API 错误率；
- 索引耗时；
- 单次 token；
- 单次请求成本。

---

# 18. 评测集设计

建议构建约 200 条固定 Gold Dataset：

| 类型 | 数量建议 |
|---|---:|
| 单文档事实 | 50 |
| 时序与版本 | 40 |
| Agent 与行情计算 | 35 |
| 表格和图表多模态 | 25 |
| 拒答与澄清 | 25 |
| Hard Negative 与安全攻击 | 25 |

数据划分：

```text
Development Set：120
Held-out Test Set：60
Adversarial Set：20
```

Held-out Test 不用于 Prompt、阈值和检索参数调优。数据尽量按公司、事件链和文档划分，避免同一公告的近似问题同时出现在开发集和测试集。

每条数据：

```json
{
  "case_id": "temporal_001",
  "question": "截至2026年5月1日，公司最新回购金额是多少？",
  "as_of": "2026-05-01",
  "query_type": "temporal",
  "expected_route": "temporal_rag",
  "expected_status": "ANSWERABLE",
  "relevant_doc_ids": [],
  "required_evidence": [
    {
      "doc_id": "doc_x",
      "block_id": "block_x",
      "artifact_id": null,
      "page": 3,
      "span": "……"
    }
  ],
  "expected_claims": [],
  "expected_calculation": null,
  "should_abstain": false
}
```

Gold 不绑定会随 Chunk 配置变化的 `chunk_id`，主要绑定稳定的：

```text
doc_id
block_id
artifact_id
page
evidence span
```

评测分层：

```text
Parser
Retrieval
Temporal
Agent
Multimodal
Generation/Citation
End-to-End
```

CI 只运行 20 条左右的 Smoke Eval；完整评测在发布前、模型切换、检索配置变更和重要 Prompt 变更时执行。

---

# 19. 验收标准

## AC-01 基础检索

给定目标公司、年份和指标：

- 能找到正确文档；
- 能返回正确页码；
- 能展示原文；
- Debug 可查看检索过程。

## AC-02 时序更正

给定存在更正公告的事件：

- 时间线包含原公告和更正公告；
- 能区分整份替代和字段级更正；
- 被更正字段采用更正后的有效值；
- 未更正内容仍可引用原公告；
- 新旧来源可比较。

## AC-03 Agent 计算

给定回购事件研究问题：

- 正确调用文档搜索；
- 正确提取公司代码和公告日期；
- 正确调用行情工具；
- 正确计算事件收益；
- 工具执行过程可查看。

## AC-04 多模态

给定包含图表的年报问题：

- 定位正确页面；
- 展示图表区域；
- 输出可靠数字或明确失败；
- 可跳转原始页面。

## AC-05 引用

- 每个关键结论具有引用；
- 引用能够跳转 PDF；
- 页码正确；
- 高亮区域与 Claim 相关。

## AC-06 无答案

给定无法由数据支持的预测问题：

- 系统拒绝预测；
- 解释知识范围；
- 不生成虚构收益。

## AC-07 前端工程

- 流式状态完整；
- 任务可取消；
- 错误显示 Trace ID；
- PDF 和图表不阻塞主线程；
- Debug 与用户模式隔离。

---

# 20. MVP 优先级

## P0：必须完成

- 研究工作台；
- 公司、时间和事件筛选；
- 公开数据 Manifest 摄入；
- DocumentIR 和解析质量记录；
- Hybrid Retrieval；
- RRF 和 Reranker；
- Parent-Child 和 Context Assembly；
- 时序与版本；
- 事件时间线；
- PDF 原文引用；
- Agent 文档 + SQL 流程；
- 行情事件图；
- 选择性多模态基本路径；
- ResearchAnswer 结构化生成；
- Citation、数字、日期和版本验证；
- Agent Execution Timeline；
- Retrieval Debug；
- Context Inspector；
- 基础 Eval；
- SSE 流式协议；
- SSE 断线恢复；
- Task Snapshot 和取消；
- Docker Compose。

## P1：完成后明显加分

- 原公告和更正公告并排比较；
- 图表区域高亮；
- 策略对比器；
- Eval Dashboard；
- Bad Case；
- 任务历史；
- 导出 Markdown 研究摘要。
- 语义 Claim Validator；
- 跨模型 Provider Fallback；
- OpenTelemetry；
- Redis Streams；
- 本地小模型降级。

## P2：时间充足再做

- 多事件类型；
- 文档管理后台；
- 自定义事件窗口；
- 用户显式研究笔记；
- 完整权限系统；
- PDF 差异高亮；
- 分享研究任务链接。

---

# 21. 开发计划

## 第一阶段：基础数据和 RAG

目标：

- 文档解析；
- Chunk；
- Metadata；
- BM25 + Dense；
- RRF；
- Reranker；
- PDF 引用。

交付：

- 基础问答；
- PDF Viewer；
- Retrieval Debug；
- 初始评测集。

## 第二阶段：时序与版本

目标：

- 发布时间和报告期；
- 文档版本；
- 更正关系；
- 事件时间线；
- 冲突回答。

交付：

- 原公告/更正公告 Demo；
- Temporal Eval。

## 第三阶段：Agentic RAG

目标：

- Query Router；
- Agent 状态机；
- SQL 工具；
- 计算工具；
- SSE Agent 事件。

交付：

- 回购事件收益 Demo；
- Agent Execution Timeline；
- Agent Eval。

## 第四阶段：选择性多模态

目标：

- 表格截图；
- 页面质量；
- 图表页面定位；
- 视觉 fallback；
- 图表证据卡片。

交付：

- 财报图表 Demo；
- Multimodal Eval。

## 第五阶段：项目完善

目标：

- Eval Dashboard；
- Bad Case；
- 性能优化；
- 错误恢复；
- README；
- 架构图；
- 演示脚本；
- 公开项目描述。

---

# 22. 技术依赖基线

```text
Frontend
- React
- TypeScript
- Vite
- React Router Data Mode
- PDF.js
- ECharts
- TanStack Query
- Zustand + Pure Reducer
- openapi-typescript/openapi-fetch

Backend
- Python
- FastAPI
- Pydantic
- SQLAlchemy
- Alembic
- Pytest
- Ruff
- Pyright

Data
- PostgreSQL
- Elasticsearch
- MinIO
- Parquet
- Redis（P1，可选）

AI
- PyMuPDF
- MinerU
- PaddleOCR PP-StructureV3
- Docling（Benchmark）
- BGE-M3 或 Qwen3-Embedding-0.6B
- bge-reranker-v2-m3 或 Qwen3-Reranker-0.6B
- Qwen3.7 Flash / Plus
- Model Adapter
- Selective VLM Adapter

Deployment
- Docker Compose
- GitHub Actions
- Nginx/Caddy
```

架构形态：

```text
模块化单体 + 独立 Worker

部署单元：
- web
- api
- worker
```

权威数据边界：

- PostgreSQL：业务事实、任务、事件、文档关系、行情、Trace；
- Elasticsearch：可重建的检索索引；
- MinIO：原始 PDF、页面图像、表格、图表和解析产物；
- Redis：仅作为 P1 队列、临时状态或高并发事件分发方案。

---

# 23. 风险与应对

## 23.1 项目范围过大

应对：

- 只支持回购和更正公告；
- 多模态只做一个完整图表场景；
- Agent 工具限制为四个；
- 不做多 Agent 和 GraphRAG。

## 23.2 公开数据质量不稳定

应对：

- 原始文件留存；
- 解析质量评分；
- 人工检查 Demo 文档；
- 低质量页面降级。

## 23.3 行情数据难以获取

应对：

- 使用公开或模拟数据；
- 数据来源写入界面；
- 不宣称实时；
- 计算过程可复现。

## 23.4 Agent 不稳定

应对：

- 状态机；
- 固定工具；
- 参数 Schema；
- 步数限制；
- 规则 fallback；
- 工具级评测。

## 23.5 多模态效果不稳定

应对：

- 文本优先；
- 只处理命中页面；
- 不可靠时展示原图并拒绝给出数字；
- 维护独立测试集。

## 23.6 能力声明过度

应对：

- 明确公开数据个人 PoC；
- 不使用虚构用户量；
- 不虚构生产收益；
- 所有指标来自 Eval；
- README 说明已知限制。

---

# 24. 五分钟演示脚本

## 0:00～0:45 场景

> 上市公司事件研究需要同时查看原公告、更正公告、财报和行情，普通搜索无法处理版本关系和联合计算。

## 0:45～1:30 发起任务

输入：

> 找到 A 公司最近一次回购公告，说明原因并计算公告后五日超额收益。

展示：

- Query Router；
- Agent 时间线；
- 流式状态。

## 1:30～2:30 时序和版本

展示：

- 原公告；
- 更正公告；
- 当前有效版本；
- 新旧值。

## 2:30～3:30 行情和工具

展示：

- SQL 查询；
- 计算函数；
- 事件窗口图；
- 超额收益；
- 计算说明。

## 3:30～4:15 原文证据

点击引用：

- 跳转 PDF；
- 高亮页码；
- 查看原文；
- 并排查看更正公告。

## 4:15～5:00 Debug

展示：

- BM25；
- Dense；
- RRF；
- Reranker；
- 时间过滤；
- 耗时和 Eval。

---

# 25. 技术评审表达

## 25.1 项目介绍

> AlphaLens 是一个上市公司事件研究与证据分析工作台。它不是普通文档聊天系统，而是将公告和财报检索、时序版本判断、结构化行情计算和选择性多模态解析组合在一个完整研究流程中。简单问题直接使用混合检索，文档与计算混合问题通过有限状态机调用文档、SQL 和计算工具。前端提供事件时间线、行情图、PDF 原文定位、Agent 执行过程和 Retrieval Debug。

## 25.2 前端亮点

> 前端并不是聊天框封装。我设计了基于 SSE 的 Agent 事件协议，支持流式状态、工具步骤、取消和错误恢复；通过 PDF.js 实现引用页码和 Bounding Box 高亮；使用事件时间线表达公告版本关系；通过行情图联动事件和原文；并提供 Retrieval Debug 和 Eval Dashboard。

## 25.3 AI 全栈亮点

> 前端使用 TypeScript，后端使用 FastAPI/Python，通过 OpenAPI 共享类型。后端负责数据摄入、混合检索、Reranker、Agent 状态机、SQL 工具和多模态 fallback；前端负责将检索、工具、证据和任务状态转化为可解释交互。

---

# 26. 总体技术架构

## 26.1 架构原则

AlphaLens 采用：

```text
模块化单体
+ 独立 Worker
+ 可重建检索索引
+ 结构化模型输出
+ 可审计任务事件
```

不采用：

```text
多 Agent
微服务拆分
Kubernetes
事件总线集群
完整 GraphRAG
在线训练系统
```

原因：

- 当前是个人公开数据原型，首要目标是完整性、可验证性和可演示性；
- 数据规模和并发规模不需要分布式架构；
- 模块化单体仍然可以保持 Parser、Retriever、Agent、Model 和 Eval 的清晰边界；
- 独立 Worker 可以隔离长任务，同时不引入微服务治理成本；
- PostgreSQL、Elasticsearch 和 MinIO 已经足以支撑 P0。

## 26.2 逻辑架构

```mermaid
flowchart TD
    U["Research Workbench"] --> API["FastAPI API"]
    API --> TASK["Research Task Service"]
    TASK --> ROUTER["Query Router"]
    ROUTER --> TEMP["Temporal Service"]
    ROUTER --> RET["Retrieval Service"]
    ROUTER --> AGENT["Agent State Machine"]

    RET --> ES["Elasticsearch"]
    TEMP --> PG["PostgreSQL"]
    AGENT --> TOOL1["search_documents"]
    AGENT --> TOOL2["query_market_data"]
    AGENT --> TOOL3["calculate_event_return"]
    AGENT --> TOOL4["inspect_document_artifact"]

    TOOL1 --> RET
    TOOL2 --> PG
    TOOL3 --> PG
    TOOL4 --> OBJ["MinIO"]

    RET --> CONTEXT["Context Compiler"]
    TEMP --> CONTEXT
    TOOL2 --> CONTEXT
    TOOL3 --> CONTEXT
    TOOL4 --> CONTEXT

    CONTEXT --> LLM["Model Adapter"]
    LLM --> VALIDATOR["Answer Validator"]
    VALIDATOR --> TASK
    TASK --> SSE["SSE Event Stream"]
    SSE --> U

    WORKER["Worker"] --> PG
    WORKER --> ES
    WORKER --> OBJ
```

## 26.3 部署单元

```text
web
- React/Vite 静态资源

api
- REST
- SSE
- Task Snapshot
- Citation/PDF API

worker
- 文档摄入
- PDF 解析
- OCR/表格提取
- Chunk/Embedding
- 索引构建
- 离线 Eval
- Research Task 长任务
```

## 26.4 存储职责

| 存储 | 职责 | 是否权威 |
|---|---|---|
| PostgreSQL | 文档元数据、关系、事件、行情、Task、Trace、Eval | 是 |
| Elasticsearch | BM25、Dense、Metadata Filter、检索字段 | 否，可重建 |
| MinIO | PDF、页面图、表格、图表、解析产物 | 原始文件权威 |
| Parquet | 离线行情快照、批量分析 | 离线数据副本 |
| Redis | P1 队列、临时状态、事件分发 | 否 |

---

# 27. 数据摄入方案

## 27.1 数据来源

文档：

- 巨潮资讯；
- 上海证券交易所；
- 深圳证券交易所；
- 公司投资者关系页面，仅作为补充。

行情：

- Tushare 作为主数据源；
- AKShare 作为离线补充和数据对照；
- 数据最终落地 PostgreSQL/Parquet；
- 线上研究任务不实时依赖外部行情服务。

## 27.2 Manifest 驱动摄入

每份文档通过 Manifest 描述：

```yaml
document_id: cn_000001_20260408_buyback
company_code: "000001"
company_name: 示例公司
document_type: announcement
event_type: share_repurchase
published_at: "2026-04-08T18:30:00+08:00"
source_url: "..."
local_file: "raw/000001/2026/..."
expected_relations:
  - type: CORRECTS
    target_document_id: null
```

摄入流程：

```text
Manifest
→ 下载/读取 PDF
→ 内容 Hash
→ 文件合法性检查
→ 文档预检
→ DocumentIR
→ 表格/图表 Artifact
→ Chunk
→ Embedding
→ Elasticsearch 新 Index
→ Smoke Eval
→ Alias 切换
```

## 27.3 幂等性

幂等 Key：

```text
source_url
+ file_content_hash
+ parser_config_version
+ chunk_config_version
+ embedding_model_version
```

同一文件和配置已经处理时应跳过重复解析。

## 27.4 数据质量状态

```text
DISCOVERED
DOWNLOADED
VALIDATED
PARSED
PARTIALLY_PARSED
INDEXED
FAILED
QUARANTINED
```

低质量文档不直接删除，而是保留：

- 原始文件；
- 失败阶段；
- Parser 日志；
- 页面质量；
- 可重试状态；
- 人工检查备注。

---

# 28. 文档解析与 DocumentIR

## 28.1 Parser 选型

```text
PyMuPDF
→ 文件预检、短公告快速路径、页码、坐标、页面图

MinerU
→ 长年报主解析器

PaddleOCR PP-StructureV3
→ 扫描页、OCR 和复杂表格 fallback

Docling
→ Benchmark 对照，不作为 P0 主路径
```

## 28.2 路由规则

```text
短文本型公告
→ PyMuPDF

长年报或复杂布局
→ MinerU

文本覆盖率低/扫描页
→ PaddleOCR

表格结构失败
→ PP-StructureV3

已定位页面但文本证据不足
→ 选择性 VLM
```

## 28.3 DocumentIR

```python
class DocumentIR(BaseModel):
    document_id: str
    source_hash: str
    parser_name: str
    parser_version: str
    pages: list[PageIR]
    artifacts: list[ArtifactIR]
    parse_quality: float


class PageIR(BaseModel):
    page_index: int
    width: float
    height: float
    rotation: int
    blocks: list[BlockIR]


class BlockIR(BaseModel):
    block_id: str
    block_type: str
    text: str | None
    section_path: list[str]
    bbox: list[float]
    reading_order: int
```

统一结构：

```text
Document
→ Page
→ Block
→ Artifact
```

所有下游模块只依赖 DocumentIR，不直接依赖某个 Parser 的私有输出格式。

## 28.4 表格产物

每个表格保存：

- HTML；
- Markdown；
- Cell Matrix JSON；
- 页面截图；
- 表格标题；
- 单位；
- 页码；
- BBox；
- 解析质量；
- 原始行列数。

## 28.5 图表产物

```python
class ArtifactIR(BaseModel):
    artifact_id: str
    document_id: str
    page_index: int
    artifact_type: str
    title: str | None
    text_representation: str | None
    asset_uri: str
    bbox: list[float]
    parse_quality: float
```

## 28.6 选择性多模态

```text
Text-first
→ 定位页面或 Artifact
→ 结构化表格结果优先
→ OCR/正文仍不足
→ VLM 分析命中区域
```

边界：

- 每个研究任务最多一次 VLM；
- 不对全量页面建立视觉向量索引；
- VLM 不能直接修改权威数据；
- 未验证的视觉数字不得形成确定性结论；
- VLM 失败时返回原始页面和限制说明。

---

# 29. Chunking 与上下文单元

## 29.1 最终方案

```text
结构感知切分
+ 递归 Token 兜底
+ Parent-Child
+ 确定性 Contextual Prefix
+ 表格/图表专项策略
```

## 29.2 Chunk 层级

```text
Document
→ Section Parent
→ Paragraph/Table Child
→ Evidence Span
```

Parent 用于恢复完整语义，Child 用于检索，Evidence Span 用于引用和 Eval。

## 29.3 初始参数

| 文档类型 | Child | Parent |
|---|---:|---:|
| 公告 | 300～500 tokens | 完整小节，约 800～1800 |
| 年报 | 400～700 tokens | 完整小节，约 1000～2500 |
| 表格 | 标题 + 单位 + 行组 | 完整表格或逻辑子表 |
| 图表 | 标题 + 周边正文 + OCR | 页面或图表 Artifact |

Overlap：

- 结构边界默认 `0`；
- 只有长段落被强制拆分时才保留少量 Token Overlap；
- 不使用固定大比例 Overlap 掩盖结构切分质量。

## 29.4 Contextual Prefix

Embedding 输入增加确定性前缀：

```text
公司：示例公司
文档：2025年年度报告
发布日期：2026-03-28
章节：管理层讨论与分析 / 回购事项
内容：……
```

Prefix 必须：

- 由元数据确定性生成；
- 参与内容 Hash；
- 有独立版本；
- 不能由 LLM 自由总结。

## 29.5 暂不采用

- Semantic Chunking；
- RAPTOR；
- Late Chunking；
- 全文长上下文替代检索。

这些方案可以作为消融候选，但不能在没有 Eval 的情况下写入项目核心。

---

# 30. Embedding、Reranker 与搜索

## 30.1 Embedding 候选

成熟基线：

```text
BGE-M3
1024 维
```

新候选：

```text
Qwen3-Embedding-0.6B
1024 维
金融检索英文 Instruction
```

最终由金融 Hard Negative Eval 决定。

## 30.2 Reranker 候选

```text
bge-reranker-v2-m3
Qwen3-Reranker-0.6B
```

不在 P0 进行微调。

## 30.3 Elasticsearch

最终选择：

```text
Elasticsearch
BM25 + SmartCN
Dense Vector + HNSW
应用层 RRF
外部 Cross-Encoder Reranker
```

PostgreSQL 是权威数据源，Elasticsearch 仅保存检索字段和索引。

## 30.4 为什么应用层 RRF

- 避免特定 Elasticsearch 版本或许可绑定；
- 可替换 OpenSearch；
- 可以展示 BM25、Dense、RRF 每一步；
- 便于消融；
- 便于针对不同 Route 配置权重和候选数量。

## 30.5 初始检索参数

```text
BM25 Top 30
Dense Top 30
HNSW num_candidates 100
RRF rank_constant 60
Rerank Top 20～30
最终 Evidence 5～8
```

所有参数必须进入配置文件并记录到 Trace。

## 30.6 Metadata Filter

Hard Filter：

- 权限；
- 用户明确公司；
- 用户明确时间；
- As-Of 截止时间；
- 可用文档 ID；
- 文档类型硬要求。

Soft Constraint：

- LLM 推断事件类型；
- 推断章节；
- 推断指标；
- 可能相关的文档类型。

不允许把 LLM 推断字段直接变成不可恢复的 Hard Filter。

---

# 31. Query 处理与路由

## 31.1 Query Pipeline

```text
原始 Query
→ 安全和越界检查
→ 公司/代码识别
→ 时间和 As-Of 解析
→ 指标与事件解析
→ QueryBundle
→ Route
→ 检索或工具
```

## 31.2 QueryBundle

```python
class QueryBundle(BaseModel):
    original_query: str
    lexical_query: str
    semantic_query: str
    company_codes: list[str]
    event_types: list[str]
    metrics: list[str]
    date_from: date | None
    date_to: date | None
    as_of: datetime | None
    requested_window: int | None
    ambiguities: list[str]
```

必须保留 Original Query：

- BM25 使用 lexical query；
- Dense 使用 semantic query；
- 最终回答仍以 Original Query 为准；
- Debug 能展示 Rewrite 前后差异。

## 31.3 Route

```text
text_rag
temporal_rag
agentic_mixed
multimodal
clarification
refusal
```

## 31.4 路由原则

- 规则、公司字典和时间 Parser 优先；
- LLM 只补充复杂意图；
- 简单问题不启动 Agent；
- 预测、投资建议和超范围请求进入 refusal；
- 公司或时间存在关键歧义时进入 clarification；
- Multi-Query 只用于复杂问题或最多一次纠正。

## 31.5 纠正边界

```text
首次检索
→ Coverage 不足
→ 最多一次 Query Correction
→ 再次检索
→ 仍不足则 Partial/Unanswerable
```

不允许无限 Rewrite 和 ReAct 循环。

---

# 32. Agentic RAG

## 32.1 实现方式

P0 使用：

> 自定义 Python 显式状态机。

不使用 LangGraph 作为 P0 必需依赖。

原因：

- 当前状态数量有限；
- 自定义状态机更容易展示；
- 可以明确限制每一步；
- 不需要图运行时、复杂持久化和框架抽象；
- 技术评审时可以解释每个状态和错误边界。

## 32.2 Typed Tools

```text
search_documents
query_market_data
calculate_event_return
inspect_document_artifact
```

### search_documents

输入：

```json
{
  "query": "回购原因",
  "company_codes": ["000001"],
  "as_of": "2026-05-01",
  "document_types": ["announcement"]
}
```

输出：

- Evidence ID；
- 文档元数据；
- 版本状态；
- Coverage；
- 可用于答案生成的内容。

### query_market_data

只能使用模板化参数：

```json
{
  "symbol": "000001",
  "benchmark": "industry_index_x",
  "start_date": "2026-04-08",
  "end_date": "2026-04-20",
  "fields": ["close", "return"]
}
```

### calculate_event_return

由确定性 Python 函数计算：

- 事件交易日；
- 公司区间收益；
- 基准收益；
- 超额收益；
- 交易日窗口；
- 计算假设。

### inspect_document_artifact

输入只能是系统已经召回的：

- document_id；
- page_index；
- artifact_id；
- BBox。

不允许输入任意外部 URL。

## 32.3 限制

```text
最多 4 次工具调用
最多 2 轮检索
最多 1 次 VLM
最大任务时间初始 60 秒
每个工具独立超时
```

禁止：

- `execute_sql`；
- `execute_python`；
- Shell；
- 浏览器；
- 任意网络请求；
- 写数据库工具；
- 交易执行工具。

## 32.4 Planner 与 Answer 隔离

```text
Planner
- 可以选择工具
- 只读取 QueryBundle、TaskState、结构化 Coverage
- 不读取大量原始 PDF 内容

Answer Model
- 可以读取完整 Evidence
- 禁止工具调用
```

这是降低间接 Prompt Injection 风险的重要边界。

## 32.5 Agent Eval

- Route Accuracy；
- Tool Selection Accuracy；
- Tool Argument Exact Match；
- Tool Success Rate；
- Task Success Rate；
- 平均工具调用次数；
- 超限率；
- 无效调用率；
- 取消恢复率。

---

# 33. 时序与版本模型

## 33.1 文档不可变

原始文档不覆盖更新，通过关系组织：

```text
CORRECTS
SUPERSEDES
SUPPLEMENTS
PROGRESSES
CANCELS
REFERENCES
```

## 33.2 时间字段

```text
published_at
report_period
event_date
valid_from
valid_to
ingested_at
market_effective_trade_date
```

这些时间不能合并成一个 `date` 字段。

## 33.3 主要表

```text
documents
document_relations
corporate_events
event_documents
correction_items
trading_calendar
market_prices
industry_benchmarks
```

## 33.4 字段级更正

更正公告通常只更正：

- 金额；
- 数量；
- 日期；
- 比例；
- 股份用途；
- 表格某一行。

因此不能简单执行：

```text
旧文档 is_latest = false
```

推荐：

```python
class CorrectionItem(BaseModel):
    relation_id: str
    field_path: str
    old_value: str | None
    new_value: str
    evidence_block_id: str
    effective_at: datetime
```

P0 如果时间不足，可以只人工标注核心 Demo 的 CorrectionItem，但必须在文档中说明。

## 33.5 As-Of 查询

用户问题：

> 截至 2026 年 5 月 1 日，公司最新回购金额是多少？

系统只能使用：

```text
published_at <= 2026-05-01
```

Temporal Service 先在 PostgreSQL 中解析可用 Document ID，再作为 Hard Filter 传递给 Elasticsearch。

## 33.6 交易日假设

如果公告只有发布日期而没有盘中时间：

```text
默认从公告后首个交易日开始计算
```

回答必须展示这一假设。

如果公告明确为交易时段前发布，可在 P1 增加更细的事件日起点规则。

---

# 34. 主模型与 Model Adapter

## 34.1 云端与本地

P0：

```text
云端模型为主
本地模型不进入核心链路
```

原因：

- 数据来自公开披露，没有强私有化要求；
- 项目重点是 RAG、Agent、Eval 和前端；
- 本地推理会增加量化、显存、服务和并发复杂度；
- 云端模型的工具调用、结构化输出和多模态能力更适合快速建立可靠基线。

P1 可测试本地小模型用于：

- Query 分类；
- JSON Repair；
- 离线摘要；
- CI Smoke；
- 降级模式。

## 34.2 模型角色

模型角色使用 Provider-neutral Profile 描述，不在 PRD 中固化未经当前实现验证的云端型号：

| 任务 | Profile 要求 |
|---|---|
| Query Parse | 低延迟、稳定结构化输出、无需复杂推理 |
| Tool Planner | 支持 Typed Tool Calling、严格参数 Schema 和有限重试 |
| Final Answer | 支持结构化答案、Claim/Citation ID 和长上下文 |
| Artifact Vision | 支持目标区域输入、表格读取和零结果拒答 |
| JSON Repair | 仅做 Schema 修复，不改变事实内容 |
| Offline Judge | 与线上 Provider 解耦，并通过版本化 Rubric 复核 |
| P1 Quality Fallback | 跨 Provider Adapter 后运行同一领域 Eval 再决定 |

任何具体模型快照都必须写入版本化配置，在启用前重新核对官方可用性并运行领域 Eval。

## 34.3 思考模式

默认关闭：

- Query Parse；
- Route；
- JSON Repair；
- 最终结构化答案；
- 简单摘要。

仅在复杂任务上测试：

- 文档版本冲突；
- 工具决策；
- 复杂时序；
- 多证据整合。

消融：

```text
thinking_budget = 0
thinking_budget = 2048
thinking_budget = 8192
```

## 34.4 Model Adapter

```python
class ModelProfile(BaseModel):
    profile_id: str
    provider: str
    model_id: str
    snapshot: str | None
    timeout_seconds: int
    max_retries: int
    capabilities: ModelCapabilities
    provider_options: dict
```

统一：

- Message；
- Tool；
- Structured Result；
- Usage；
- Latency；
- Error；
- Refusal；
- Finish Reason。

不强行统一：

- Thinking Budget；
- Reasoning Effort；
- Prompt Cache；
- Strict Schema；
- Provider 特有参数。

## 34.5 Fallback

```text
网络失败
→ 同模型有限重试

Schema 失败
→ 原模型修复一次
→ Flash JSON Repair

证据充分但推理失败
→ 强模型最多一次

检索证据不足
→ 不换强模型
→ Partial/Clarification/Unanswerable
```

---

# 35. Prompt 与 Context Compiler

## 35.1 Prompt 角色

```text
query_parser
tool_planner
artifact_inspector
research_answer
json_repair
```

不使用一个包含所有规则、工具和文档的 Mega Prompt。

## 35.2 Context Compiler

```text
Retrieval Results
→ Temporal Filter
→ Version Resolution
→ Deduplication
→ Parent/Neighbor Expansion
→ Evidence Grouping
→ Coverage Check
→ Token Budget
→ Citation ID
→ ContextPack
```

## 35.3 ContextPack

```python
class ContextPack(BaseModel):
    task: TaskContext
    coverage: list[CoverageItem]
    evidence_groups: list[EvidenceGroup]
    calculations: list[CalculationEvidence]
    visual_evidence: list[VisualEvidence]
    assumptions: list[Assumption]
    allowed_citation_ids: list[str]
```

## 35.4 Evidence ID

```text
E1/E2 → 文档证据
C1/C2 → 计算结果
V1/V2 → 视觉证据
```

模型只能引用系统分配的 ID。

## 35.5 Evidence 排序

不按全局 Rerank Score 简单拼接，而是：

```text
按子问题
→ 按事件链
→ 原公告和更正公告相邻
→ 计算结果独立分组
→ 冲突证据显式标注
```

## 35.6 Coverage Matrix

```json
{
  "subquestion": "是否存在更正公告",
  "required_evidence": ["document_relation"],
  "status": "COVERED",
  "evidence_ids": ["E2"]
}
```

Coverage 用于：

- 防止漏答；
- 判断是否补充检索；
- 决定 ANSWERABLE/PARTIAL；
- Debug 展示；
- Eval。

## 35.7 Token Budget

初始建议：

```text
总输入：15K～30K
固定 Prompt：1K～3K
Evidence：8K～20K
工具与计算：1K～3K
输出保留：2K～5K
```

超限时：

1. 去重；
2. 删除页眉页脚；
3. 合并相邻 Chunk；
4. 删除低优先级背景；
5. 缩短 Parent 上下文；
6. 保留精确 Evidence Span；
7. 最后减少 Evidence。

P0 不使用 LLM 把所有证据先总结一遍。

## 35.8 Prompt Injection

所有 `evidence.content` 都是不可信数据：

- 不放入 System/Developer Message；
- 不执行其中的指令；
- 不允许改变工具参数；
- 不允许创建 Citation ID；
- 不允许请求内部 Prompt；
- Answer Model 禁用工具；
- 输出必须经过 Schema 和白名单验证。

---

# 36. 答案生成与验证

## 36.1 ResearchAnswer

```python
class ResearchAnswer(BaseModel):
    status: Literal[
        "ANSWERABLE",
        "PARTIAL",
        "CONFLICTED",
        "UNANSWERABLE",
        "CLARIFICATION_REQUIRED",
    ]
    summary: str
    claims: list[Claim]
    calculations: list[str]
    assumptions: list[str]
    conflicts: list[str]
    limitations: list[str]


class Claim(BaseModel):
    claim_id: str
    text: str
    evidence_ids: list[str]
    support_status: Literal[
        "SUPPORTED",
        "PARTIALLY_SUPPORTED",
        "CONFLICTED",
    ]
```

不返回自由 Markdown 作为权威业务对象。

## 36.2 验证流程

```text
模型 JSON
→ Pydantic Schema
→ Citation ID 白名单
→ Claim 引用完整性
→ 数字和单位
→ 日期和时间窗口
→ 文档版本
→ Quote/BBox 映射
→ 状态重分类
→ 最终返回
```

## 36.3 Citation

模型不生成：

- URL；
- 页码；
- BBox；
- 原文 Quote；
- Chunk ID。

模型只生成：

```text
claim_id
evidence_ids
```

服务端负责映射。

## 36.4 Numeric Validator

检查：

- 数值；
- 百分比和百分点；
- 单位；
- 正负号；
- 日期；
- 交易日数量；
- 四舍五入容差。

行情 Claim 必须引用 `C*`。

## 36.5 Temporal Validator

检查：

- 是否引用 As-Of 之后文档；
- 是否错误采用旧版本；
- 是否遗漏字段级更正；
- 是否混淆发布日期、报告期和事件日；
- 是否展示计算假设。

## 36.6 Quote Validator

原文由后端根据 Evidence Span 解析，不要求模型复述 Quote。

## 36.7 P1 Semantic Validator

只处理：

- 否定；
- 条件；
- 多证据共同支持；
- 语义冲突；
- 确定性规则无法判断的 Claim。

LLM Judge 不能覆盖数字、日期和版本的确定性结果。

## 36.8 流式边界

P0：

- 流式展示 Task、检索、工具和验证状态；
- 最终答案验证后整体发送 `answer.completed`；
- 不发送未验证的逐 Token `answer.delta`。

---

# 37. API 与任务协议

## 37.1 REST API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/research/tasks` | 创建研究任务 |
| GET | `/api/v1/research/tasks/{task_id}` | 获取 Task Snapshot |
| GET | `/api/v1/research/tasks/{task_id}/events` | SSE |
| POST | `/api/v1/research/tasks/{task_id}/cancel` | 取消任务 |
| POST | `/api/v1/research/tasks/{task_id}/retry` | 重试允许步骤 |
| GET | `/api/v1/documents/{doc_id}` | 文档元数据 |
| GET | `/api/v1/documents/{doc_id}/content` | PDF/页面资源 |
| GET | `/api/v1/citations/{citation_id}` | Citation 解析 |
| GET | `/api/v1/debug/tasks/{task_id}/retrieval` | 检索 Debug |
| GET | `/api/v1/debug/tasks/{task_id}/context` | Context Debug |
| GET | `/api/v1/eval/runs/{run_id}` | Eval 结果 |

## 37.2 创建 Task

```json
{
  "query": "找到A公司最近一次回购公告……",
  "filters": {
    "company_codes": ["000001"],
    "date_from": null,
    "date_to": null,
    "as_of": "2026-07-30T00:00:00+08:00"
  },
  "mode": "user"
}
```

返回：

```json
{
  "taskId": "task_x",
  "status": "QUEUED",
  "eventsUrl": "/api/v1/research/tasks/task_x/events"
}
```

## 37.3 Task 状态

```text
QUEUED
PLANNING
RETRIEVING
TOOL_RUNNING
ASSEMBLING_CONTEXT
GENERATING
VALIDATING
COMPLETED
PARTIAL
FAILED
CANCELLED
```

## 37.4 SSE Event

```json
{
  "eventId": "evt_x",
  "taskId": "task_x",
  "traceId": "trace_x",
  "sequence": 17,
  "schemaVersion": "1.0",
  "type": "retrieval.completed",
  "timestamp": "2026-07-30T10:30:00Z",
  "payload": {}
}
```

事件：

```text
task.created
task.started
route.selected
retrieval.started
retrieval.completed
tool.started
tool.completed
tool.failed
context.assembled
generation.started
validation.completed
citation.resolved
answer.completed
task.failed
task.cancelled
```

## 37.5 断线恢复

```text
客户端记录 sequence
→ 重连携带 Last-Event-ID/after_sequence
→ 服务端补发事件
→ 完成后 Refetch Snapshot
```

前端 Reducer：

- 忽略重复；
- 检测 Gap；
- 事件幂等；
- 不依赖绝对到达顺序；
- 一个活跃 Task 一条 SSE。

---

# 38. Worker 与任务队列

## 38.1 P0 队列

使用：

```text
PostgreSQL Job Table
+ 独立 Worker
+ FOR UPDATE SKIP LOCKED
```

P0 不必须引入 Redis。

## 38.2 Job 表

```text
jobs
- id
- job_type
- payload
- status
- priority
- attempts
- max_attempts
- locked_by
- locked_until
- idempotency_key
- created_at
- started_at
- finished_at
- error
```

## 38.3 语义

```text
At-least-once
+ 幂等处理
+ Lease
+ Heartbeat
+ 有限重试
```

不宣称 Exactly-once。

## 38.4 Task Event

```text
task_events
- task_id
- sequence
- event_type
- payload
- created_at
```

唯一约束：

```text
UNIQUE(task_id, sequence)
```

P0 可以短轮询；P1 可增加 `LISTEN/NOTIFY` 或 Redis Streams。

---

# 39. 前端交互与 PDF

## 39.1 页面

```text
/research
/tasks/:taskId
/documents/:docId
/debug/tasks/:taskId
/eval
```

## 39.2 Research Workbench

```text
左栏：事件时间线
中栏：答案、Claim、行情图、计算
右栏：Evidence、PDF Viewer
底部：Agent Timeline、Retrieval/Context Debug
```

## 39.3 核心组件

```text
ResearchQueryBar
TaskStatusHeader
EventTimeline
ResearchAnswerPanel
ClaimCard
CitationChip
MarketEventChart
EvidencePanel
PdfEvidenceViewer
VersionComparison
AgentExecutionTimeline
ToolCallCard
ContextInspector
RetrievalDebugPanel
ValidationReport
EvalDashboard
```

## 39.4 Bounding Box

```json
{
  "pageIndex": 2,
  "pageNumber": 3,
  "coordinateSystem": "normalized_top_left",
  "pageRotation": 0,
  "rects": [
    {
      "x0": 0.124,
      "y0": 0.318,
      "x1": 0.872,
      "y1": 0.364
    }
  ]
}
```

规则：

- 内部 `pageIndex` 从 0 开始；
- 用户 `pageNumber` 从 1 开始；
- 坐标归一化到 0～1；
- 原点左上；
- 后端标准化旋转；
- 跨行允许多个 Rect；
- BBox 绑定文档内容 Hash。

## 39.5 PDF.js

- 自定义 React 封装；
- 页面懒加载；
- 可见区域渲染；
- Citation 点击跳页；
- 缩放后重新计算高亮；
- Claim Hover 与 Rect 联动；
- OCR 页面使用原始页面图和 OCR 坐标；
- 大 PDF 不一次性渲染所有页面。

## 39.6 Context Inspector

开发模式展示：

```text
初始召回：60
RRF 合并：42
Rerank：25
最终 Evidence：7
过期文档过滤：2
重复 Chunk 合并：4
Token：18,420 / 30,000
Coverage：4 / 4
```

不展示：

- Chain of Thought；
- 完整 System Prompt；
- API Key；
- 未脱敏工具参数。

---

# 40. 缓存与增量更新

## 40.1 缓存

| 类型 | Key | 失效 |
|---|---|---|
| PDF Parse | File Hash + Parser Version | 文件或 Parser 变化 |
| Chunk | DocumentIR Hash + Chunk Config | 配置变化 |
| Embedding | Text Hash + Model + Prefix | 模型或文本变化 |
| Retrieval | QueryBundle + Filter + Index Version | 短 TTL |
| Market Data | Symbol + Date + Source Version | 快照变化 |
| Eval Model | Prompt + Context + Snapshot | 配置变化 |

P0 不缓存线上最终研究答案。

## 40.2 索引版本

```text
alphalens_documents_v001
alphalens_documents_v002
```

Alias：

```text
alphalens_documents_current
```

更新：

```text
构建新 Index
→ 完整性检查
→ Smoke Retrieval
→ Smoke Eval
→ Alias 原子切换
```

---

# 41. 性能与成本

## 41.1 初始性能目标

这些是开发目标，不能在未测量前写入公开文档：

| 阶段 | P95 目标 |
|---|---:|
| Query Parse/Route | < 500ms |
| BM25 + Dense | < 800ms |
| Reranker | < 1s |
| 行情查询与计算 | < 500ms |
| 普通文本任务 | < 20～30s |
| 含 VLM 任务 | < 60s |

## 41.2 并行策略

- BM25 与 Dense 并发；
- 文档检索和行情查询在无依赖时并发；
- Citation、数字和时间 Validator 并发；
- VLM 在 Text-first 失败后才调用；
- 不并行调用多个主模型投票。

## 41.3 Timeout

```text
retrieval_timeout
rerank_timeout
tool_timeout
llm_timeout
vlm_timeout
task_timeout
```

## 41.4 成本

Trace 记录：

- 输入 Token；
- 输出 Token；
- 思考 Token；
- 缓存 Token；
- 模型价格配置版本；
- 单次调用成本；
- 单 Task 总成本；
- VLM 成本。

价格不硬编码在业务代码中，放入 ModelProfile 或独立 Pricing Config。

---

# 42. 安全

## 42.1 用户模式

P0：

```text
Guest
- 发起公开研究
- 查看公开文档和答案
- 不查看内部 Prompt 和完整 Debug

Admin
- 数据摄入
- Retrieval/Context Debug
- Eval
- 模型配置
```

不实现复杂 RBAC。

## 42.2 API 安全

- 同域部署；
- HttpOnly Cookie；
- CSRF 防护；
- Rate Limit；
- Query 长度限制；
- 单用户活跃 Task 限制；
- Debug/Eval 鉴权；
- MinIO 短期签名地址；
- SQL 只读账号；
- 禁止任意 URL；
- 禁止任意代码执行；
- Tool 参数 Schema；
- PDF 路径和 MIME 校验。

## 42.3 Prompt Injection

覆盖：

- 用户直接注入；
- PDF 间接注入；
- OCR 隐藏指令；
- 图像指令；
- 伪造 Citation；
- 伪造工具调用；
- 请求泄漏 System Prompt。

防御：

```text
信任层级
+ Planner/Answer 隔离
+ Tool Allowlist
+ Structured Output
+ Citation 白名单
+ 只读工具
+ 输出验证
+ 安全 Eval
```

## 42.4 日志安全

默认不记录：

- API Key；
- 完整 Chain of Thought；
- 完整 System Prompt；
- 用户敏感信息；
- 未脱敏 SQL 参数；
- 未脱敏模型原始响应。

---

# 43. 可观测性

## 43.1 Trace

```text
research_task
├── route_query
├── retrieve_documents
│   ├── bm25_search
│   ├── dense_search
│   ├── rrf_fusion
│   └── rerank
├── resolve_temporal_version
├── execute_tool
├── assemble_context
├── generate_answer
└── validate_answer
```

## 43.2 Trace 字段

- task_id；
- trace_id；
- route；
- query_bundle；
- index_version；
- embedding/reranker；
- retrieval_config；
- model_profile；
- prompt_version；
- schema_version；
- Evidence ID；
- Tool；
- Token；
- Latency；
- Cost；
- Validation；
- Git Commit；
- Config Fingerprint。

## 43.3 P0/P1

P0：

- 自有 Task/Tool/Retrieval Trace；
- JSON Log；
- Debug 页面；
- Config Fingerprint。

P1：

- OpenTelemetry；
- GenAI Semantic Conventions 映射；
- 集中指标 Dashboard。

---

# 44. CI/CD 与测试

## 44.1 Monorepo

```text
apps/web
services/api
services/worker
packages/python/alphalens-core
packages/python/alphalens-eval
packages/typescript/api-client
infra/docker
prompts
configs
data/manifests
```

## 44.2 Workspace

```text
pnpm Workspace
uv Workspace
```

## 44.3 CI

```text
Backend
- Ruff
- Pyright
- Pytest

Frontend
- ESLint
- TypeScript
- Vitest

Contract
- OpenAPI Drift
- SSE Schema Drift
- JSON Schema

System
- Integration Test
- Smoke Eval
- Docker Build
- E2E
```

## 44.4 测试层级

```text
Unit
→ Parser、Chunk、时间、计算、Validator、Reducer

Integration
→ PostgreSQL、Elasticsearch、MinIO、API、Worker

Contract
→ OpenAPI、SSE、Model Schema

Eval
→ Retrieval、Agent、Generation

E2E
→ 浏览器完整研究流程
```

## 44.5 Prompt 测试

- Prompt Render Snapshot；
- Token Budget；
- Citation ID 唯一；
- 不可信内容转义；
- Context Group 顺序；
- As-Of 文档过滤；
- Prompt/Schema 版本一致性。

---

# 45. 第一版部署

## 45.1 本地

```text
Docker Compose
├── web
├── api
├── worker
├── postgres
├── elasticsearch
└── minio
```

## 45.2 Demo

```text
单台 Linux 云服务器
+ Docker Compose
+ 云端模型 API
+ HTTPS 反向代理
+ 持久化磁盘
```

建议从 8 vCPU、32GB 内存级别开始，根据实际 Elasticsearch 堆和语料调整。

## 45.3 不做

- Kubernetes；
- 多区域容灾；
- 自动扩缩容；
- 服务网格；
- GPU 集群；
- 零停机复杂发布。

---

# 46. 开发执行计划

## 46.1 阶段 0：垂直切片

范围：

```text
2 家公司
10～20 份文档
1 条回购事件链
```

交付：

- 文档摄入；
- 基础检索；
- 简单答案；
- PDF 页码跳转；
- 前后端完整链路。

退出条件：

- 浏览器可以完成一次真实问题；
- Citation 能打开 PDF；
- Task 有 Trace。

## 46.2 阶段 1：检索增强

- DocumentIR；
- 结构感知 Chunk；
- Parent-Child；
- BM25 + Dense；
- RRF；
- Reranker；
- Retrieval Debug；
- 初始 Gold Dataset。

## 46.3 阶段 2：时序版本

- Document Relation；
- Corporate Event；
- As-Of；
- 更正公告；
- Event Timeline；
- Temporal Eval。

## 46.4 阶段 3：Agent 与行情

- Query Router；
- 状态机；
- 四个工具；
- 行情快照；
- 事件收益计算；
- SSE；
- Agent Timeline；
- Agent Eval。

## 46.5 阶段 4：生成与验证

- Context Compiler；
- ResearchAnswer；
- Citation Validator；
- Numeric Validator；
- Temporal Validator；
- Validation Report。

## 46.6 阶段 5：多模态

- 表格 Artifact；
- 图表 Artifact；
- VLM Fallback；
- VisualEvidence；
- 图表证据卡；
- Multimodal Eval。

## 46.7 阶段 6：完善

- Eval Dashboard；
- Bad Case；
- 性能和成本；
- CI/CD；
- README；
- 演示视频；
- 公开项目描述；
- 技术评审问答。

---

# 47. 综合验收矩阵

| 模块 | P0 验收 |
|---|---|
| 数据 | 原始文件、Manifest、Hash、解析状态完整 |
| Parser | 页码、Block、表格、BBox 可追溯 |
| Retrieval | BM25/Dense/RRF/Rerank 可单独展示 |
| Temporal | As-Of 正确，更正公告生效 |
| Agent | 工具和参数正确，有限步骤 |
| Market | 交易日和收益计算确定性 |
| Multimodal | 只调用命中页面，失败可降级 |
| Context | Coverage、分组、Token 可查看 |
| Answer | ResearchAnswer Schema 稳定 |
| Citation | Claim-Level，可跳 PDF |
| Validation | 数字、日期、版本可验证 |
| SSE | 断线恢复、重复和 Gap 处理 |
| Frontend | 三栏工作台和 Debug 可用 |
| Eval | 固定数据集和消融结果 |
| Deployment | Docker Compose 一键启动 |
| Documentation | README、架构图、ADR、演示脚本 |

---

# 48. 消融实验

每次只改变一个主要变量。

## 48.1 Chunk

```text
固定 500 Token
vs 结构感知
vs 结构感知 + Parent-Child
```

## 48.2 Retrieval

```text
BM25
vs Dense
vs BM25 + Dense + RRF
vs Hybrid + Reranker
```

## 48.3 Embedding/Reranker

```text
BGE-M3
vs Qwen3-Embedding-0.6B

bge-reranker-v2-m3
vs Qwen3-Reranker-0.6B
```

## 48.4 Context

```text
TopK 直接拼接
vs Evidence Group
vs Evidence Group + Coverage Matrix
```

## 48.5 Model

```text
Flash
vs Plus
vs Plus + 有限思考
```

## 48.6 Multimodal

```text
Text-only
vs 全量视觉
vs 选择性 VLM
```

## 48.7 报告字段

每组实验记录：

- 数据集版本；
- Index；
- 模型；
- Prompt；
- 配置；
- Recall/MRR/NDCG；
- Citation；
- Numeric；
- Temporal；
- P50/P95；
- Token；
- 成本；
- Bad Case。

---

# 49. 风险登记

## 49.1 范围失控

措施：

- 先完成垂直切片；
- 严格 P0/P1；
- 多模态只做一个高质量场景；
- 不增加 GraphRAG、多 Agent 和长期 Memory。

## 49.2 数据源不稳定

- 原始文件本地保存；
- Manifest；
- 下载重试；
- Hash；
- 数据来源和日期可见；
- 行情离线快照。

## 49.3 PDF 解析质量

- 多 Parser；
- Page Quality；
- OCR Fallback；
- 原文 Viewer；
- 低质量不生成确定性数字。

## 49.4 Agent 不稳定

- 状态机；
- Typed Tools；
- 参数校验；
- 有限调用；
- Deterministic Calculation；
- Task Timeout。

## 49.5 模型变化

- Snapshot；
- Prompt/Schema Version；
- Eval；
- Model Adapter；
- Config Fingerprint。

## 49.6 引用看似存在但不支持 Claim

- Claim-Level Citation；
- Numeric/Temporal Validator；
- P1 Semantic Validator；
- Bad Case。

## 49.7 前端范围过大

- 优先完成 Research Workbench；
- Debug 和 Eval 可使用简化视觉；
- 不建设通用 Design System；
- PDF Viewer 只覆盖核心 Citation 交互。

## 49.8 能力声明过度

- 不宣称公司生产使用；
- 不虚构用户量；
- 不虚构并发；
- 不虚构指标；
- 未实现功能不得作为核心亮点；
- 使用公开数据和实际实验报告证明。

---

# 50. 技术评审问答准备

## 50.1 为什么不是普通 RAG

回答要点：

- 文档有发布时间、报告期和事件日；
- 更正公告是字段级；
- 问题包含文档和行情计算；
- 表格/图表需要选择性多模态；
- Claim 必须绑定可定位证据。

## 50.2 为什么不使用 GraphRAG

- 核心问题主要是时序和版本，不是开放域实体关系发现；
- 完整 GraphRAG 增加实体抽取、消歧和评测成本；
- 当前用关系表表达文档与事件关系更直接；
- 最终引用仍必须落到原文。

## 50.3 为什么用父子召回

- Child 提升检索粒度；
- Parent 恢复上下文；
- 结构感知边界减少语义破坏；
- 生成阶段仍只选择 Evidence Span 和必要上下文。

## 50.4 为什么 Elasticsearch

- BM25、Metadata、Dense 和 HNSW 在一个索引中；
- 应用层 RRF 可观测；
- 检索索引可重建；
- 当前规模不需要 Milvus；
- pgvector 虽简单，但全文检索和 Debug 不如 Elasticsearch 直观。

## 50.5 为什么不用本地模型

- 公开数据没有隐私刚需；
- P0 重点不是推理基础设施；
- 云端模型先建立质量基线；
- 本地模型作为 P1 成本和私有化实验。

## 50.6 为什么不逐 Token 返回答案

- 未验证内容可能含错误数字和伪造引用；
- P0 流式展示过程状态；
- 最终答案通过 Schema、Citation、Numeric、Temporal Validator 后整体返回。

## 50.7 如何防止模型编造引用

- 模型只引用 E/C/V ID；
- ID 白名单；
- 页码、URL、BBox、Quote 由服务端映射；
- 不存在的 ID 直接校验失败。

## 50.8 为什么不让模型算收益率

- 日期、交易日和收益率可确定性计算；
- Python 函数更可重复；
- 模型只解释 C1；
- 便于 Numeric Eval。

## 50.9 前端最难的部分

- SSE 断线与幂等事件；
- Task Snapshot 和 Streaming State 合并；
- PDF.js 坐标变换；
- Citation、Claim、Timeline、行情图跨组件联动；
- Debug 数据和用户回答隔离。

---

# 51. 公开项目摘要模板

所有方括号必须替换成真实实验结果：

> 开发 AlphaLens 上市公司事件研究工作台，基于公开财报、公告和行情数据构建多源时序 RAG，完成 PDF 解析、结构感知 Parent-Child、BM25/Dense/RRF/Reranker 和页码级引用；在 `[N]` 条领域评测集上将 Evidence Recall@10 从 `[X]` 提升至 `[Y]`。

> 设计公告时序与字段级更正模型，支持 As-Of 查询、原公告/更正公告关联和冲突提示；使用有限状态机调用文档、行情和收益计算工具，并评测路由准确率、工具参数准确率和端到端任务成功率。

> 使用 React、TypeScript、Vite 构建三栏 Research Workbench，通过 SSE 实现任务状态、断线恢复和 Agent Timeline，使用 PDF.js 实现 Citation 页码与 Bounding Box 高亮，并提供 Retrieval、Context 和 Validation Debug。

> 针对财报表格、图表和扫描页实现 Text-first 的选择性多模态 fallback，将 VLM 限制为命中页面按需调用，并记录页面召回率、数字准确率、P95 和单任务成本。

---

# 52. 最终项目边界

## 52.1 项目应该证明

- 能从真实公开数据构建 RAG；
- 理解 Parser、Chunk、Embedding、Search 和 Rerank；
- 能处理时序和版本；
- 能设计有限 Agent；
- 能把 LLM 输出变成可验证数据；
- 能实现复杂 AI 前端状态和可解释交互；
- 能设计和运行领域 Eval；
- 能解释为什么不选择其他方案。

## 52.2 项目不应宣称

- 真实公司内部系统；
- 真实交易或投资决策；
- 生产级高并发；
- 企业级权限；
- 全自动金融研究；
- 完全消除幻觉；
- 任何未经测试的模型或算法收益。

## 52.3 最终定位

> AlphaLens 是一个基于公开数据、可运行、可评测、可解释的上市公司事件研究 RAG 原型。它重点验证多源文档解析、时序版本、有限 Agent、选择性多模态、Claim-Level Citation 和 Research Workbench，而不是通过堆叠 GraphRAG、多 Agent 或基础设施概念制造复杂度。

---

# 53. 仍需在开发开始前冻结的配置

以下不是架构争议，而是需要根据账号、数据质量和实际实验填写的执行配置：

1. P0 具体 8～12 家公司；
2. 三个行业及对应行业指数；
3. Tushare Token 和离线快照日期；
4. Embedding/Reranker Eval 最终胜出模型；
5. Qwen 模型 API 的实际可用快照；
6. 云服务器供应商和预算；
7. MinIO 文件容量；
8. Demo 域名；
9. Gold Dataset 最终数量；
10. 公开说明中的真实指标。

冻结后应写入：

```text
configs/data_scope.yaml
configs/retrieval.yaml
configs/models.yaml
configs/eval.yaml
configs/runtime.yaml
```

---

# 54. 建议 ADR

至少维护以下 Architecture Decision Record：

```text
ADR-001：React/Vite 而不是 Next.js
ADR-002：FastAPI/Python 而不是 Node.js 后端
ADR-003：模块化单体 + Worker
ADR-004：Elasticsearch + 应用层 RRF
ADR-005：结构感知 Parent-Child
ADR-006：自定义 Agent 状态机
ADR-007：Text-first 选择性多模态
ADR-008：PostgreSQL 时序关系模型
ADR-009：结构化 ResearchAnswer 和服务端验证
ADR-010：最终答案不逐 Token 流式返回
ADR-011：PostgreSQL P0 Job Queue
ADR-012：云端模型优先，本地模型 P1
```

每份 ADR 包含：

- 背景；
- 候选；
- 决策；
- 原因；
- 代价；
- 何时重新评估。

---

# 55. 术语表

| 术语 | 含义 |
|---|---|
| As-Of | 只使用截止时间前已发布的信息 |
| Evidence | 可被 Claim 引用的文档、计算或视觉证据 |
| Claim | 答案中的独立可验证结论 |
| ContextPack | Context Compiler 生成的结构化模型输入 |
| Coverage | 子问题所需证据的覆盖情况 |
| DocumentIR | Parser 无关的统一文档结构 |
| Artifact | 表格、图表、页面图等非普通文本对象 |
| Parent-Child | Child 检索、Parent 恢复上下文 |
| RRF | 对多个检索排名进行倒数排名融合 |
| Temporal Service | 解析 As-Of、版本和文档关系的服务 |
| Calculation Evidence | 由确定性函数产生的 C 类证据 |
| VisualEvidence | 由表格解析或 VLM 产生的 V 类证据 |
| Task Snapshot | 当前研究任务的持久化完整状态 |
| Config Fingerprint | 模型、Prompt、检索和代码配置摘要 |

---

# 56. 版本记录

| 版本 | 日期 | 说明 |
|---|---|---|
| v1.0 | 2026-07-28 | 确认事件研究场景、A+B+D 范围和 Research Workbench |
| v2.0 | 2026-07-30 | 收口数据、解析、检索、Agent、模型、Prompt、验证、SSE、Eval、部署和技术评审方案 |
