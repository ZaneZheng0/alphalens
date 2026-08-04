import { HealthStatus } from '../features/health/HealthStatus'
import { ResearchWorkbench } from '../features/research/ResearchWorkbench'

export function ResearchPage() {
  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href="/research" aria-label="AlphaLens 研究工作台">
          <span className="brand-mark" aria-hidden="true">
            A
          </span>
          <span>
            <strong>AlphaLens</strong>
            <small>Evidence Research Workbench</small>
          </span>
        </a>

        <div className="topbar-meta">
          <span className="fixture-badge">Single Agent + temporal RAG</span>
          <HealthStatus />
        </div>
      </header>

      <ResearchWorkbench />

      <footer className="page-footer">
        <span>Public filing fixture</span>
        <span>No investment advice</span>
        <span>M14 · typed tools + replayable SSE</span>
      </footer>
    </main>
  )
}
