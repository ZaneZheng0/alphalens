# 量化投研 RAG 秋招项目：基础版与可选增长点

> 目标：回到上一版可控、好讲、能落地的架构，不继续堆叠 Deep Research、Evidence Graph、多 Agent 等复杂概念。
> 原则：先做完整基础版，再从增长点中选择 1～2 个，不建议全部加入。

---

# 1. 基础版定位

## 项目名称

> **AlphaLens：面向量化投研的多源 RAG 研究助手**

## 解决的问题

量化研究员需要在财报、公告、研究论文和结构化行情数据中查找信息，但存在：

- 文档来源分散；
- 股票代码、指标名等精确查询与语义查询并存；
- 年份、报告期和公告版本容易混淆；
- 财务表格和 PDF 版面复杂；
- 文档解释和数值计算混合；
- 回答必须有来源和页码。

## 基础版核心场景

### 场景一：事实查询

> A 公司 2024 年研发费用是多少？请给出原文和页码。

### 场景二：跨年度比较

> 比较 A 公司 2022—2024 年海外收入占比的变化。

### 场景三：多文档归纳

> 公司最近三年披露的供应链风险发生了什么变化？

### 场景四：文档与行情数据联合查询

> 找到最近一次回购公告，并计算公告后五个交易日的累计收益率。

---

# 2. 基础版技术架构

```text
公开财报/公告/论文
→ PDF 解析、OCR、表格提取
→ 数据清洗、去重、版本登记
→ 章节感知分块 + Parent-Child Chunk
→ Metadata
→ Embedding
→ Elasticsearch BM25 + Dense Retrieval
→ RRF
→ Reranker
→ 父块和相邻块扩展
→ 引用级答案生成
```

结构化数据：

```text
行情/财务数据库
→ 只读 SQL
→ Python 确定性计算
→ 与文档证据合并
```

## 基础版必须包含

1. PDF 解析和页码映射；
2. 数据清洗和表格处理；
3. 章节感知 Parent-Child Chunk；
4. 公司、年份、报告期和文档类型 Metadata；
5. BM25 + Dense + RRF；
6. Reranker；
7. 原文引用和无答案拒答；
8. SQL/Python 结构化数据工具；
9. 固定评测集和消融实验；
10. PDF 高亮和 Retrieval Debug UI。

完成这些内容，项目本身已经足够支撑 AI 应用、AI 全栈和普通 RAG 岗位。

---

# 3. 可选增长点总览

| 编号 | 增长点 | 面试价值 | 实现成本 | 追问风险 | 推荐程度 |
|---|---|---:|---:|---:|---:|
| A | 时序与版本 RAG | 5 | 2 | 1 | 很推荐 |
| B | 有边界的 Agentic RAG | 5 | 3 | 2 | 很推荐 |
| C | 检索算法实验 | 5 | 3 | 1 | 推荐 |
| D | 选择性多模态 | 4 | 3 | 2 | 推荐 |
| E | Claim 与引用验证 | 4 | 3 | 2 | 可选 |
| F | 轻量 Graph-assisted RAG | 3 | 4 | 4 | 谨慎选择 |
| G | Research/报告生成模式 | 4 | 5 | 5 | 暂不推荐 |
| H | 长期 Memory | 2 | 3 | 3 | 优先级低 |

---

# 4. 增长点 A：时序与版本 RAG

## 做什么

为文档增加：

```text
publish_date
report_period
effective_from
effective_to
version
is_correction
supersedes_doc_id
```

系统能够识别：

- 原公告；
- 更正公告；
- 季报和年报；
- 不同报告期；
- 旧数据和最新有效数据。

## 演示问题

> A 公司 2024 年年报披露的收入是多少？后续是否有更正？

系统输出：

```text
原年报披露为 X。
后续更正公告将其调整为 Y。
本回答采用 Y，并同时展示两个来源。
```

## 为什么值得做

- 非常符合金融场景；
- 实现成本不高；
- 容易做成明确 Demo；
- 可以讨论时间过滤、版本、数据冲突和信息有效期；
- 不容易被质疑是在堆概念。

## 面试追问

- publish date 和 report period 有什么区别？
- 更正公告如何关联原文档？
- 新文档是否一定覆盖旧文档？
- 如何处理不同统计口径？
- 时间过滤是在召回前还是召回后？

## 适合岗位

- 所有 RAG/AI 应用岗位；
- 金融科技岗位；
- 搜索和知识库岗位。

---

# 5. 增长点 B：有边界的 Agentic RAG

## 做什么

不做自由 Agent，只实现有限状态机。

工具：

```text
search_documents
query_financial_database
calculate_event_return
fetch_page_or_table
```

限制：

```text
最多 4 次工具调用
查询改写最多 1 次
SQL 只读
计算必须调用 Python 函数
证据不足直接拒答
```

## 演示问题

> 找到 A 公司最近一次回购公告，并计算公告后五个交易日收益率。

执行过程：

```text
检索公告
→ 提取股票代码和公告日期
→ 查询行情
→ 计算收益率
→ 合并公告和计算结果
```

## 为什么值得做

- Agent 有自然业务原因；
- 能讲工具调用、状态机、SQL 和失败恢复；
- 不需要复杂多智能体；
- 与当前 Agent/AI 全栈岗位匹配。

## 面试追问

- 为什么不直接让模型自由 ReAct？
- 如何控制循环和成本？
- 工具参数错误怎么办？
- SQL 如何保证安全？
- 如何评测 Agent？
- 简单问题为什么不走 Agent？

## 适合岗位

- Agent 工程师；
- AI 应用工程师；
- AI 全栈工程师。

---

# 6. 增长点 C：检索算法实验

## 做什么

重点增加实验深度，而不是增加产品功能。

对比：

```text
固定 Chunk vs 章节感知 Chunk
Dense Only vs BM25 + Dense
不同 Embedding
有无 Metadata Filter
有无 RRF
有无 Reranker
不同 Top-K
Exact KNN vs HNSW
```

指标：

- Recall@K；
- MRR；
- NDCG；
- P95；
- 索引时间；
- 单次成本；
- Reranker 延迟。

## 为什么值得做

- 开发风险低；
- 能证明不是只会调用框架；
- 面试官容易围绕实验继续追问；
- 真实指标能够增强项目可信度。

## 面试追问

- BM25 为什么对股票代码有效？
- RRF 为什么比直接加权分数稳定？
- HNSW 为什么损失 Recall？
- Top-K 如何选择？
- Reranker 为什么只处理候选集？
- Embedding 如何构造 Hard Negative？

## 适合岗位

- RAG/搜索工程师；
- 算法应用岗位；
- 后端和 AI Infra 偏应用岗位。

---

# 7. 增长点 D：选择性多模态

## 做什么

不做全量多模态，只处理：

- 财务表格；
- 柱状图和饼图；
- 扫描页；
- OCR 失败页面。

流程：

```text
普通正文 → 文本 RAG
表格 → Markdown/HTML + 截图
图表问题 → 定位页面后调用视觉模型
低质量扫描件 → OCR/VLM Fallback
```

## 演示问题

> 根据年报中的柱状图，比较三个地区的收入占比。

## 为什么值得做

- 金融 PDF 有自然多模态需求；
- 页面高亮和图表展示效果好；
- 能发挥前端优势；
- 只做一个完整场景即可。

## 面试追问

- 为什么不对所有页面使用视觉模型？
- OCR 文本和视觉结果冲突怎么办？
- 图表数字如何验证？
- 页面如何定位？
- 多模态结果如何评测？

## 适合岗位

- AI 全栈；
- AI 产品工程；
- 多模态应用；
- 前端偏 AI 岗位。

---

# 8. 增长点 E：Claim 与引用验证

## 做什么

答案生成后拆成若干结论：

```text
Claim
→ 找到对应引用
→ 检查引用是否支持
→ 检查数字、单位和时间
→ 标记 Supported/Unsupported/Conflict
```

## 示例

```json
{
  "claim": "A公司2024年海外收入增长13.5%",
  "evidence_id": "page_38_table_2",
  "status": "supported"
}
```

## 为什么值得做

- 能增强金融场景可信度；
- 比复杂 Deep Research 更容易控制；
- 可以讨论幻觉、引用和事实一致性；
- 与 Eval 能自然结合。

## 面试追问

- Claim 如何拆分？
- 验证器是否也会出错？
- 数字如何确定性验证？
- 引用完整率如何计算？
- 是否需要另一个大模型？
- 增加多少延迟？

## 适合岗位

- 可靠性方向；
- 金融、医疗、法律等高可信应用；
- RAG 评测岗位。

---

# 9. 增长点 F：轻量 Graph-assisted RAG

## 做什么

只建立简单关系：

```text
公司 → 行业
公司 → 产品
公司 → 政策
公告 → 公司
更正公告 → 原公告
```

图用于：

- 实体别名；
- 查询扩展；
- 找相关公司；
- 找上下游；
- 辅助多跳检索。

最终答案仍然引用原始文档。

## 为什么需要谨慎

- 实体抽取和消歧比想象中困难；
- 很容易变成“只是把数据放进 Neo4j”；
- 图更新、关系时间和图评测都可能被追问；
- 对精确财务指标帮助有限。

## 什么时候选择

只有当你明确想做：

- 行业关系；
- 产业链；
- 政策影响；
- 多公司关联；

再考虑加入。

## 不要写成

> 完整 GraphRAG 系统。

更合理的名称：

> Graph-assisted Query Expansion。

---

# 10. 不建议当前选择的增长点

## Research/报告生成模式

风险：

- 任务规划复杂；
- 评测困难；
- 延迟和成本高；
- 容易变成多个 Prompt 串联；
- 很难在秋招前做扎实。

除非基础版已经完整，否则不建议加入。

## 长期 Memory

长期 Memory 可以讲：

- 用户偏好；
- 研究笔记；
- 历史问题。

但它和当前核心业务关系不如检索、时序和 Agent 强，容易分散开发时间。

第一版只需要保留短期会话和用户显式保存的笔记。

---

# 11. 推荐组合

## 组合一：最稳妥版本

```text
基础版
+ 时序与版本 RAG
+ 检索算法实验
```

特点：

- 技术扎实；
- 风险最低；
- 最容易顶住追问；
- 适合 RAG、搜索、AI 应用岗位。

## 组合二：最适合你的版本

```text
基础版
+ 时序与版本 RAG
+ 有边界的 Agentic RAG
+ 一个选择性多模态场景
```

特点：

- 有金融领域特色；
- 有 Agent 亮点；
- 有前端演示效果；
- 开发范围仍然可控；
- 最适合 AI 全栈和 Agent 岗位。

## 组合三：偏搜索算法

```text
基础版
+ 检索算法实验
+ Claim 引用验证
+ 少量 HNSW 参数实验
```

特点：

- 实验和指标丰富；
- 容易讨论检索原理；
- 适合 RAG、搜索和算法应用岗位。

## 组合四：偏前端和产品展示

```text
基础版
+ Agentic RAG
+ 选择性多模态
+ Retrieval Debug UI
+ Eval Dashboard
```

特点：

- 演示效果最好；
- 能发挥前端优势；
- 适合 AI 全栈和前端偏 AI 岗位。

## 组合五：偏知识图谱

```text
基础版
+ 时序 RAG
+ 轻量 Graph-assisted Query Expansion
```

特点：

- 适合产业链、公司关系和政策影响场景；
- 实现和追问风险较高；
- 不推荐作为默认选择。

---

# 12. 针对你的最终推荐

结合你目前是：

- 量化公司业务背景；
- AI 初创团队；
- 前端/AI 全栈；
- 目标是大厂秋招；
- 希望项目好讲但不要过于复杂；

最推荐：

```text
基础版
+ A：时序与版本 RAG
+ B：有边界的 Agentic RAG
+ D：一个选择性多模态场景
```

其中优先级：

```text
A > B > D
```

如果开发时间不足，只做：

```text
基础版 + 时序 RAG + Agentic SQL
```

如果开发时间充足，再增加：

```text
一个图表多模态 Demo
```

不建议当前加入：

```text
完整 GraphRAG
Deep Research
多 Agent
长期 Memory
Embedding 微调
全量视觉索引
```

---

# 13. 选择时需要回答的问题

选择增长点前，先确定目标岗位。

## 如果更想投 AI 全栈/Agent

选择：

```text
A + B + D
```

## 如果更想投 RAG/搜索

选择：

```text
A + C + E
```

## 如果更想突出前端

选择：

```text
B + D + Debug UI
```

## 如果更想投知识图谱

选择：

```text
A + F
```

但需要接受更高的开发和追问风险。

---

# 14. 最终原则

增长点不是越多越好。

每增加一个功能，都必须具备：

1. 一个明确业务问题；
2. 一条完整执行链路；
3. 一个可演示案例；
4. 一组真实评测指标；
5. 至少一个失败案例；
6. 一份为什么选择和为什么不选择其它方案的解释。

如果无法提供这些证据，就不应将该功能写成项目核心。

---

# 15. 已确认最终选型：A + B + D

最终项目确定为：

```text
基础版 RAG
+ A：时序与版本 RAG
+ B：有边界的 Agentic RAG
+ D：选择性多模态
```

项目名称建议保持：

> **AlphaLens：面向量化投研的多源时序 Agentic RAG 研究助手**

技术副标题：

> 支持金融文档混合检索、公告版本追踪、结构化数据工具调用和选择性多模态解析。

---

## 15.1 最终整体架构

```mermaid
flowchart LR
    A["财报/公告/论文"] --> B["PDF解析、OCR、表格与页面提取"]
    B --> C["清洗、去重、版本登记"]
    C --> D["章节感知 Parent-Child Chunk"]
    D --> E["Embedding 与索引"]

    Q["用户问题"] --> R["意图、实体、时间解析"]
    R --> Router{"Query Router"}

    Router -->|普通文本问题| F["BM25 + Dense + Metadata Filter"]
    Router -->|时序问题| T["时间、报告期、版本与更正关系过滤"]
    Router -->|文档+计算| G["有限 Agent 状态机"]
    Router -->|图表/扫描页| V["选择性多模态解析"]

    T --> F
    F --> H["RRF + Reranker"]
    H --> I["父块/相邻块扩展"]

    G --> F
    G --> S["只读 SQL / Python 计算"]

    V --> M["原始页面、表格和图表证据"]
    I --> O["引用级答案生成"]
    S --> O
    M --> O
    O --> P["回答、页码、日期、版本和风险提示"]
```

---

## 15.2 Query Router

路由输出：

```json
{
  "route": "text_rag | temporal_rag | agentic_mixed | multimodal",
  "entities": [],
  "date_range": null,
  "report_periods": [],
  "document_types": [],
  "requires_calculation": false,
  "requires_visual": false
}
```

路由规则：

### Text RAG

适合：

- 单文档事实；
- 风险解释；
- 管理层观点；
- 论文方法查询。

### Temporal RAG

适合：

- 最近一次公告；
- 某一报告期；
- 新旧数据比较；
- 是否存在更正；
- 截止某一日期的有效信息。

### Agentic Mixed

适合：

- 先查文档，再查行情；
- 先提取事件日期，再计算；
- 需要多个确定性工具；
- 需要一次查询分解。

### Multimodal

适合：

- 图表；
- 扫描件；
- OCR 失败页面；
- 文本解析不完整的复杂表格。

---

## 15.3 A：时序与版本 RAG 的落地范围

文档字段：

```json
{
  "publish_date": "2025-04-01",
  "report_period": "2024",
  "effective_from": "2025-04-01",
  "effective_to": null,
  "version": 2,
  "is_correction": true,
  "supersedes_doc_id": "old_document_id"
}
```

第一版只处理三种关系：

```text
更正公告 → 原公告
年报 → 对应报告期
新版本文档 → 旧版本文档
```

不构建复杂时间知识图谱。

### 回答策略

如果存在更正：

```text
原文档披露：X
更正公告披露：Y
最终采用：Y
理由：更正公告发布时间更晚，并明确替代原数据
```

### 时序检索顺序

```text
解析用户时间
→ 转换为绝对日期/报告期
→ Metadata Filter
→ 排除已失效版本
→ Hybrid Retrieval
→ 检查更正关系
→ 生成答案
```

---

## 15.4 B：Agentic RAG 的落地范围

只实现四个工具：

```text
search_documents
query_market_data
calculate_event_return
fetch_document_artifact
```

Agent 状态：

```text
Parse Query
→ Choose Tool
→ Execute
→ Validate Result
→ Continue or Generate
```

执行限制：

- 最多 4 次工具调用；
- 文档查询改写最多 1 次；
- SQL 使用只读账户；
- SQL 使用模板和参数；
- 单个工具设置超时；
- 计算使用 Python 函数；
- 证据不足时拒答；
- 不使用多 Agent；
- 不允许无限 ReAct。

### 核心 Agent Demo

问题：

> 找到 A 公司最近一次回购公告，并计算公告发布后五个交易日的累计收益率。

执行链路：

```text
search_documents
→ 找到回购公告
→ 提取股票代码和公告日期
→ query_market_data
→ calculate_event_return
→ 生成结果并引用公告
```

### Agent Eval

- Route Accuracy；
- Tool Selection Accuracy；
- Tool Argument Accuracy；
- Tool Success Rate；
- 平均工具调用次数；
- 无效工具调用率；
- 任务成功率；
- P95 延迟；
- 单次成本。

---

## 15.5 D：选择性多模态的落地范围

第一版只支持：

1. 表格；
2. 柱状图或饼图；
3. 扫描页；
4. OCR 低质量页面。

### 数据摄入

每个页面保存：

```json
{
  "doc_id": "document_x",
  "page_number": 42,
  "page_image_uri": "……",
  "ocr_text": "……",
  "tables": [],
  "charts": [],
  "parse_quality": 0.82
}
```

### 文本优先

```text
正常正文
→ 文本索引

可结构化表格
→ Markdown/HTML + 表格截图

图表或低质量页面
→ 页面定位后调用视觉模型
```

视觉模型不处理整个知识库，只处理检索后命中的少量页面。

### 核心多模态 Demo

问题：

> 根据 A 公司年报中的柱状图，比较三个地区的收入占比。

执行链路：

```text
文本检索定位章节
→ 找到图表页
→ 裁剪图表区域
→ 视觉模型读取图例和数字
→ 检查附近正文
→ 输出结果和页面截图引用
```

### 多模态 Eval

对比：

```text
OCR Text Only
Structured Table
Visual Page
Selective Multimodal
```

指标：

- 页面召回率；
- 表格/图表数字准确率；
- 引用页码准确率；
- 多模态调用率；
- P95 延迟；
- 单次视觉调用成本。

---

## 15.6 最终四个演示问题

### Demo 1：基础混合检索

> A 公司 2024 年研发费用是多少？

展示：

- Metadata Filter；
- BM25 与 Dense；
- RRF；
- Reranker；
- 表格和页码。

### Demo 2：时序与更正

> A 公司 2024 年年报数据后续是否发生过更正？

展示：

- 发布时间；
- 报告期；
- 原文档与更正公告；
- `supersedes` 关系；
- 新旧值冲突。

### Demo 3：Agentic RAG

> 找到最近一次回购公告，并计算公告后五日收益率。

展示：

- Query Router；
- Agent 状态机；
- 文档检索；
- SQL；
- Python 计算；
- Tool Trace。

### Demo 4：选择性多模态

> 根据年报图表比较三个地区的收入占比。

展示：

- 页面定位；
- 图表裁剪；
- 视觉解析；
- 页面截图；
- 数字验证。

---

## 15.7 最终评测集组成

建议 160～200 条：

| 类型 | 数量建议 |
|---|---:|
| 单文档事实 | 35 |
| 跨文档/跨年度 | 30 |
| 时序与更正公告 | 25 |
| 文档 + SQL Agent | 25 |
| 表格和图表 | 20 |
| 无答案和拒答 | 20 |
| 干扰、冲突和攻击 | 15 |

必须保留以下消融：

```text
Dense Only
BM25 + Dense
+ Metadata Filter
+ RRF
+ Reranker
+ Temporal Version Filter
```

Agent 和多模态单独评测，不与基础检索混成一个总分。

---

## 15.8 开发顺序

### 第一阶段：基础版

- 文档解析；
- Chunk；
- Metadata；
- Hybrid Search；
- Reranker；
- 引用；
- Eval；
- Debug UI。

### 第二阶段：A 时序 RAG

- 发布时间与报告期；
- 文档版本；
- 更正关系；
- 冲突回答。

### 第三阶段：B Agentic RAG

- Query Router；
- SQL 工具；
- 计算函数；
- Agent Trace；
- Agent Eval。

### 第四阶段：D 选择性多模态

- 表格截图；
- 页面质量判断；
- 图表页面定位；
- VLM Fallback；
- 多模态 Eval。

---

## 15.9 最终简历写法

> **AlphaLens——面向量化投研的多源时序 Agentic RAG 研究助手**
>
> - 使用公开财报、公告和行情数据构建金融领域 RAG 系统，完成 PDF 解析、表格提取、章节感知 Parent-Child Chunk、增量索引和页码级引用。
> - 实现 BM25、Dense Retrieval、Metadata Filter、RRF 和 Cross-Encoder Reranker，通过固定领域评测集验证 Recall@K、引用准确率、延迟和成本。
> - 设计公告时序与版本体系，支持报告期过滤、原公告与更正公告关联、新旧证据冲突提示和有效数据选择。
> - 采用有限状态机实现 Agentic RAG，根据问题路由文档检索、只读 SQL 和 Python 计算工具，并评测路由准确率、工具参数准确率和任务成功率。
> - 针对财报表格、图表和扫描页面实现选择性多模态解析，在文本证据不足时对命中页面调用视觉模型并返回页面级引用。
> - 开发 RAG Debug UI，展示 BM25/Dense 召回、RRF/Rerank 排名、Agent 工具调用、PDF 原文和多模态页面证据。

所有指标必须替换为真实实验结果。

---

## 15.10 最终范围约束

确定加入：

```text
A：时序与版本 RAG
B：有限 Agentic RAG
D：选择性多模态
```

明确不加入：

```text
完整 GraphRAG
Deep Research
多 Agent
Evidence Graph
复杂长期 Memory
全量视觉索引
Embedding 微调
Reranker 微调
强化学习
```

如果时间不足：

```text
优先保证基础版和 A
其次完成 B
D 只保留一个完整图表 Demo
```
