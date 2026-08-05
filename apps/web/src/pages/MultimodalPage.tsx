import { WorkspaceHeader } from '../app/WorkspaceHeader'
import { MultimodalEvidenceWorkbench } from '../features/multimodal/MultimodalEvidenceWorkbench'

export function MultimodalPage() {
  return (
    <main className="app-shell app-shell--multimodal">
      <WorkspaceHeader badge="Text-first visual evidence" />
      <MultimodalEvidenceWorkbench />
      <footer className="page-footer">
        <span>Apple 2024 Form 10-K · PDF 23</span>
        <span>No investment advice</span>
        <span>M20 · selective multimodal evidence</span>
      </footer>
    </main>
  )
}
