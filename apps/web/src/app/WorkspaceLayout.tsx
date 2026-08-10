import { Suspense } from 'react'
import { Outlet, useLocation } from 'react-router-dom'

import { HealthStatus } from '../features/health/HealthStatus'
import { useLocale } from './localeContext'
import { WorkspaceHeader } from './WorkspaceHeader'

const routeMeta = [
  {
    match: (pathname: string) =>
      pathname === '/research' || pathname.startsWith('/tasks/'),
    section: ['研究工作区', 'Research workspace'],
    title: ['事件研究', 'Event research'],
    description: [
      '从问题到 Filing、行情计算与可核验引用。',
      'From a question to filings, market calculations, and verifiable citations.',
    ],
  },
  {
    match: (pathname: string) => pathname === '/corrections',
    section: ['证据工作区', 'Evidence workspace'],
    title: ['更正与版本', 'Corrections & versions'],
    description: [
      '比较原始披露、更正字段与当时有效版本。',
      'Compare original disclosures, corrected fields, and effective versions.',
    ],
  },
  {
    match: (pathname: string) => pathname === '/multimodal',
    section: ['证据工作区', 'Evidence workspace'],
    title: ['图表与表格证据', 'Visual evidence'],
    description: [
      '只在文本不足时检查目标页面和结构化单元格。',
      'Inspect targeted pages and structured cells only when text is insufficient.',
    ],
  },
  {
    match: (pathname: string) => pathname === '/foundation',
    section: ['系统工作区', 'System workspace'],
    title: ['数据与索引基础', 'Data foundation'],
    description: [
      '查看语料、切分、向量与索引的不可变身份。',
      'Inspect immutable corpus, chunk, vector, and index identities.',
    ],
  },
  {
    match: (pathname: string) => pathname === '/eval',
    section: ['系统工作区', 'System workspace'],
    title: ['评测控制台', 'Evaluation'],
    description: [
      '按数据切分、失败样本与工程边界检查质量。',
      'Review quality by split, failure case, and engineering boundary.',
    ],
  },
  {
    match: (pathname: string) => pathname === '/operations',
    section: ['系统工作区', 'System workspace'],
    title: ['文档运维', 'Document operations'],
    description: [
      '以固定动作检查和重建制品，不开放任意命令。',
      'Verify and rebuild artifacts through typed actions, never arbitrary commands.',
    ],
  },
] as const

export function WorkspaceLayout() {
  const location = useLocation()
  const { text } = useLocale()
  const meta =
    routeMeta.find((candidate) => candidate.match(location.pathname)) ??
    routeMeta[0]

  return (
    <div className="workspace-shell">
      <WorkspaceHeader />
      <div className="workspace-content">
        <header className="workspace-contextbar">
          <div>
            <span>{text(meta.section[0], meta.section[1])}</span>
            <strong>{text(meta.title[0], meta.title[1])}</strong>
            <p>{text(meta.description[0], meta.description[1])}</p>
          </div>
          <div className="workspace-contextbar__status">
            <span className="workspace-mode-badge">
              {text('公开数据 · 本地原型', 'Public data · Local prototype')}
            </span>
            <HealthStatus />
          </div>
        </header>

        <Suspense fallback={<RouteLoading />}>
          <Outlet />
        </Suspense>

        <footer className="workspace-footer">
          <span>
            {text(
              '证据研究原型，不构成投资建议',
              'Evidence research prototype · Not investment advice',
            )}
          </span>
          <span>production_approved=false</span>
        </footer>
      </div>
    </div>
  )
}

function RouteLoading() {
  const { text } = useLocale()

  return (
    <main className="route-loading" aria-live="polite">
      <span className="route-loading__orb" aria-hidden="true" />
      <strong>{text('正在载入工作区…', 'Loading workspace…')}</strong>
      <small>
        {text(
          '页面模块按需加载，研究状态不会丢失。',
          'Feature modules load on demand; research state is preserved.',
        )}
      </small>
    </main>
  )
}
