import { WorkspaceHeader } from '../app/WorkspaceHeader'
import { OperationsWorkbench } from '../features/operations/OperationsWorkbench'

export function OperationsPage() {
  return (
    <main className="app-shell app-shell--operations">
      <WorkspaceHeader badge="Admin operations ledger" />
      <OperationsWorkbench />
      <footer className="page-footer">
        <span>123 immutable documents</span>
        <span>Typed plans · explicit CLI</span>
        <span>M23 · delete denied + audited</span>
      </footer>
    </main>
  )
}
