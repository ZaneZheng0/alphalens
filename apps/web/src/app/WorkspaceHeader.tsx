import { NavLink } from 'react-router-dom'
import type { ReactNode } from 'react'

import { type Locale, useLocale } from './localeContext'

type IconName =
  | 'research'
  | 'corrections'
  | 'visual'
  | 'foundation'
  | 'eval'
  | 'operations'

interface WorkspaceNavLink {
  to: string
  icon: IconName
  label: readonly [string, string]
  hint: readonly [string, string]
}

interface WorkspaceNavSection {
  label: readonly [string, string]
  links: readonly WorkspaceNavLink[]
}

const navSections: readonly WorkspaceNavSection[] = [
  {
    label: ['研究', 'Research'],
    links: [
      {
        to: '/research',
        icon: 'research',
        label: ['事件研究', 'Event research'],
        hint: ['提问、计算与引用', 'Ask, calculate, cite'],
      },
      {
        to: '/corrections',
        icon: 'corrections',
        label: ['更正与版本', 'Corrections'],
        hint: ['比较有效版本', 'Compare versions'],
      },
      {
        to: '/multimodal',
        icon: 'visual',
        label: ['图表证据', 'Visual evidence'],
        hint: ['表格、图表与页面', 'Tables, charts, pages'],
      },
    ],
  },
  {
    label: ['系统', 'System'],
    links: [
      {
        to: '/foundation',
        icon: 'foundation',
        label: ['数据基础', 'Data foundation'],
        hint: ['语料与索引身份', 'Corpus & index'],
      },
      {
        to: '/eval',
        icon: 'eval',
        label: ['评测', 'Evaluation'],
        hint: ['质量与失败样本', 'Quality & failures'],
      },
      {
        to: '/operations',
        icon: 'operations',
        label: ['文档运维', 'Operations'],
        hint: ['检查与固定重建', 'Verify & rebuild'],
      },
    ],
  },
]

export function WorkspaceHeader() {
  const { locale, setLocale, text } = useLocale()

  const navigation = (
    <>
      {navSections.map((section) => (
        <section className="workspace-nav-section" key={section.label[1]}>
          <span>{text(section.label[0], section.label[1])}</span>
          {section.links.map((link) => (
            <NavLink key={link.to} to={link.to}>
              <WorkspaceIcon name={link.icon} />
              <span>
                <strong>{text(link.label[0], link.label[1])}</strong>
                <small>{text(link.hint[0], link.hint[1])}</small>
              </span>
            </NavLink>
          ))}
        </section>
      ))}
    </>
  )

  return (
    <>
      <aside className="workspace-sidebar">
        <a className="workspace-brand" href="/research" aria-label="AlphaLens">
          <span className="workspace-brand__mark" aria-hidden="true">
            AL
          </span>
          <span>
            <strong>AlphaLens</strong>
            <small>{text('证据研究台', 'Evidence research')}</small>
          </span>
        </a>

        <nav className="workspace-navigation" aria-label="AlphaLens workspaces">
          {navigation}
        </nav>

        <div className="workspace-sidebar__footer">
          <div className="workspace-principle">
            <i aria-hidden="true" />
            <span>
              <strong>{text('证据优先', 'Evidence first')}</strong>
              <small>{text('引用由服务端解析', 'Server-resolved citations')}</small>
            </span>
          </div>
          <LocaleSwitch locale={locale} setLocale={setLocale} />
        </div>
      </aside>

      <header className="workspace-mobilebar">
        <a className="workspace-brand" href="/research" aria-label="AlphaLens">
          <span className="workspace-brand__mark" aria-hidden="true">
            AL
          </span>
          <strong>AlphaLens</strong>
        </a>
        <LocaleSwitch locale={locale} setLocale={setLocale} />
        <nav aria-label="AlphaLens mobile workspaces">{navigation}</nav>
      </header>
    </>
  )
}

function LocaleSwitch({
  locale,
  setLocale,
}: {
  locale: Locale
  setLocale: (locale: Locale) => void
}) {
  const { text } = useLocale()

  return (
    <div className="locale-switch" aria-label={text('语言', 'Language')}>
      <button
        aria-pressed={locale === 'zh-CN'}
        onClick={() => setLocale('zh-CN')}
        type="button"
      >
        中文
      </button>
      <button
        aria-pressed={locale === 'en-US'}
        onClick={() => setLocale('en-US')}
        type="button"
      >
        EN
      </button>
    </div>
  )
}

function WorkspaceIcon({ name }: { name: IconName }) {
  const paths: Record<IconName, ReactNode> = {
    research: (
      <>
        <circle cx="11" cy="11" r="5.5" />
        <path d="m15.3 15.3 4.2 4.2" />
      </>
    ),
    corrections: (
      <>
        <path d="M5 7h11" />
        <path d="m13 4 3 3-3 3" />
        <path d="M19 17H8" />
        <path d="m11 14-3 3 3 3" />
      </>
    ),
    visual: (
      <>
        <rect x="4" y="5" width="16" height="14" rx="2" />
        <circle cx="9" cy="10" r="1.5" />
        <path d="m6.5 17 4.2-4 2.8 2.5 2.4-2 2.6 3.5" />
      </>
    ),
    foundation: (
      <>
        <ellipse cx="12" cy="6.5" rx="7" ry="3" />
        <path d="M5 6.5v5c0 1.7 3.1 3 7 3s7-1.3 7-3v-5" />
        <path d="M5 11.5v5c0 1.7 3.1 3 7 3s7-1.3 7-3v-5" />
      </>
    ),
    eval: (
      <>
        <path d="M5 19V9" />
        <path d="M11 19V5" />
        <path d="M17 19v-7" />
        <path d="M3 19h18" />
      </>
    ),
    operations: (
      <>
        <path d="M14.7 6.3a4 4 0 0 0-5 5L4.5 16.5a2.1 2.1 0 0 0 3 3l5.2-5.2a4 4 0 0 0 5-5l-2.4 2.4-3-3 2.4-2.4Z" />
      </>
    ),
  }

  return (
    <svg
      aria-hidden="true"
      className="workspace-nav-icon"
      fill="none"
      viewBox="0 0 24 24"
    >
      <g stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7">
        {paths[name]}
      </g>
    </svg>
  )
}
