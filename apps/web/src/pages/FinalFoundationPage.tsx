import { WorkspaceHeader } from '../app/WorkspaceHeader'
import { FinalFoundationWorkbench } from '../features/final-foundation/FinalFoundationWorkbench'

export function FinalFoundationPage() {
  return (
    <main className="app-shell app-shell--final-foundation">
      <WorkspaceHeader badge="Final corpus ledger" />
      <FinalFoundationWorkbench />
      <footer className="page-footer">
        <span>11 companies · 3 industries</span>
        <span>Final test sealed</span>
        <span>M21 · corpus + split + index</span>
      </footer>
    </main>
  )
}
