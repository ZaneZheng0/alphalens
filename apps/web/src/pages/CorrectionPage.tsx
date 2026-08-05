import { WorkspaceHeader } from '../app/WorkspaceHeader'
import { CorrectionResearchWorkbench } from '../features/corrections/CorrectionResearchWorkbench'

export function CorrectionPage() {
  return (
    <main className="app-shell app-shell--corrections">
      <WorkspaceHeader badge="Field-level temporal RAG" />
      <CorrectionResearchWorkbench />
      <footer className="page-footer">
        <span>Official TransUnion filings</span>
        <span>No investment advice</span>
        <span>M19 · correction-aware As-Of</span>
      </footer>
    </main>
  )
}
