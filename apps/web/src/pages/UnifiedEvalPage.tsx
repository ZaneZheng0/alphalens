import { WorkspaceHeader } from '../app/WorkspaceHeader'
import { UnifiedEvalWorkbench } from '../features/unified-eval/UnifiedEvalWorkbench'

export function UnifiedEvalPage() {
  return (
    <main className="app-shell app-shell--unified-eval">
      <WorkspaceHeader badge="Admin quality control" />
      <UnifiedEvalWorkbench />
      <footer className="page-footer">
        <span>200 immutable Cases</span>
        <span>Admin only · CSRF protected</span>
        <span>M22 · quality + security + performance</span>
      </footer>
    </main>
  )
}
