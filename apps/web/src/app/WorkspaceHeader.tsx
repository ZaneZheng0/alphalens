import { NavLink } from 'react-router-dom'

import { HealthStatus } from '../features/health/HealthStatus'

export function WorkspaceHeader({
  badge,
}: {
  badge: string
}) {
  return (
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

      <nav className="workspace-nav" aria-label="AlphaLens workspaces">
        <NavLink to="/research">Research agent</NavLink>
        <NavLink to="/corrections">Correction timeline</NavLink>
        <NavLink to="/multimodal">Visual evidence</NavLink>
        <NavLink to="/foundation">Final foundation</NavLink>
        <NavLink to="/eval">Eval control room</NavLink>
        <NavLink to="/operations">Document operations</NavLink>
      </nav>

      <div className="topbar-meta">
        <span className="fixture-badge">{badge}</span>
        <HealthStatus />
      </div>
    </header>
  )
}
