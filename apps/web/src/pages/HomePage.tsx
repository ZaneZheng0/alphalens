import { HealthStatus } from '../features/health/HealthStatus'

const modules = [
  {
    code: '01',
    name: 'Evidence workspace',
    description: '研究答案、事件时间线、行情图与 PDF 引用将在同一工作台协作。',
  },
  {
    code: '02',
    name: 'Auditable pipeline',
    description: '检索、工具、上下文组装与验证步骤将通过结构化事件呈现。',
  },
  {
    code: '03',
    name: 'Measured quality',
    description: '所有检索和生成策略都必须经过固定领域评测集验证。',
  },
]

export function HomePage() {
  return (
    <main className="shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="AlphaLens 首页">
          <span className="brand-mark" aria-hidden="true">
            A
          </span>
          <span>
            <strong>AlphaLens</strong>
            <small>Evidence Research Workbench</small>
          </span>
        </a>

        <HealthStatus />
      </header>

      <section className="hero" aria-labelledby="page-title">
        <div className="hero-copy">
          <p className="eyebrow">M0 / engineering foundation</p>
          <h1 id="page-title">
            让每一个研究结论，
            <span>都能回到证据现场。</span>
          </h1>
          <p className="hero-description">
            AlphaLens 面向上市公司事件研究，将公告、财报、行情计算和原文引用组织成可验证的研究流程。
            当前版本只建立工程骨架，不提供任何未经实现的 RAG 能力。
          </p>
        </div>

        <aside className="system-rail" aria-label="M0 系统边界">
          <div className="rail-label">Bootstrap ledger</div>
          <dl>
            <div>
              <dt>Web</dt>
              <dd>React / Vite</dd>
            </div>
            <div>
              <dt>API</dt>
              <dd>FastAPI</dd>
            </div>
            <div>
              <dt>Worker</dt>
              <dd>Python process</dd>
            </div>
            <div>
              <dt>Mode</dt>
              <dd>Contracts first</dd>
            </div>
          </dl>
        </aside>
      </section>

      <section className="module-grid" aria-label="产品工程原则">
        {modules.map((module) => (
          <article className="module-card" key={module.code}>
            <span className="module-code">{module.code}</span>
            <h2>{module.name}</h2>
            <p>{module.description}</p>
          </article>
        ))}
      </section>

      <footer className="page-footer">
        <span>Public-data prototype</span>
        <span>No investment advice</span>
        <span>Build 0.1.0</span>
      </footer>
    </main>
  )
}
