import { WorkspaceHeader } from '../app/WorkspaceHeader'
import { ResearchWorkbench } from '../features/research/ResearchWorkbench'

export function ResearchPage() {
  return (
    <main className="app-shell">
      <WorkspaceHeader badge="Single Agent + temporal RAG" />

      <ResearchWorkbench />

      <footer className="page-footer">
        <span>Public filing fixture</span>
        <span>No investment advice</span>
        <span>M14 · typed tools + replayable SSE</span>
      </footer>
    </main>
  )
}
