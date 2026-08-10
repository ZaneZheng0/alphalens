import type {
  FormEvent,
  KeyboardEvent,
} from 'react'

import { useLocale } from '../../app/localeContext'
import type { AgentResearchFilters } from './agentApi'

export interface AgentQuerySample {
  label: string
  query: string
  filters: AgentResearchFilters
}

interface ResearchControlsProps {
  disabled: boolean
  filters: AgentResearchFilters
  onChangeFilters: (filters: AgentResearchFilters) => void
  onChangeQuery: (query: string) => void
  onSelectSample: (sample: AgentQuerySample) => void
  onSubmit: () => void
  pending: boolean
  query: string
  samples: readonly AgentQuerySample[]
}

const WINDOW_PRESETS = [5, 10, 20] as const

export function ResearchControls({
  disabled,
  filters,
  onChangeFilters,
  onChangeQuery,
  onSelectSample,
  onSubmit,
  pending,
  query,
  samples,
}: ResearchControlsProps) {
  const { text } = useLocale()
  const update = (patch: Partial<AgentResearchFilters>) => {
    onChangeFilters({
      ...filters,
      ...patch,
      companyCodes:
        patch.companyCodes ?? [...filters.companyCodes],
      eventTypes: patch.eventTypes ?? [...filters.eventTypes],
      documentTypes:
        patch.documentTypes ?? [...filters.documentTypes],
    })
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    onSubmit()
  }

  const handleQueryKeyDown = (
    event: KeyboardEvent<HTMLTextAreaElement>,
  ) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      onSubmit()
    }
  }
  const scopeSummary = [
    filters.companyCodes[0] ?? text('自动识别公司', 'Auto company'),
    filters.asOf ?? text('未设置截止日', 'No As-Of'),
    filters.windowSessions
      ? `${filters.windowSessions}D`
      : text('自动窗口', 'Auto window'),
    filters.benchmark ?? text('默认基准', 'Default benchmark'),
  ].join(' · ')

  return (
    <form className="research-controls" onSubmit={handleSubmit}>
      <div className="research-controls__query">
        <div>
          <label htmlFor="agent-query">
            {text('你想研究什么？', 'What do you want to research?')}
          </label>
          <span>
            {text(
              'Enter 运行 · Shift+Enter 换行',
              'Enter to run · Shift+Enter for a new line',
            )}
          </span>
        </div>
        <textarea
          aria-describedby="agent-query-contract"
          aria-label={text(
            '文档 + 行情联合研究问题',
            'Filings and market research question',
          )}
          id="agent-query"
          onChange={(event) => {
            onChangeQuery(event.target.value)
          }}
          onKeyDown={handleQueryKeyDown}
          rows={3}
          value={query}
        />
      </div>

      <div
        className="agent-query-samples"
        aria-label={text('研究问题示例', 'Example research questions')}
      >
        <span>{text('试试示例', 'Try an example')}</span>
        {samples.map((sample) => (
          <button
            key={sample.label}
            onClick={() => {
              onSelectSample(sample)
            }}
            type="button"
          >
            {sample.label}
          </button>
        ))}
      </div>

      <details className="research-controls__scope">
        <summary>
          <span>
            <strong>{text('研究范围', 'Research scope')}</strong>
            <small>{scopeSummary}</small>
          </span>
          <b>{text('调整条件', 'Adjust')}</b>
        </summary>

        <fieldset className="research-controls__fieldset" disabled={disabled}>
          <legend>
            <span>{text('核心条件', 'Core scope')}</span>
            <strong>
              {text(
                '这些条件会真实进入检索与计算',
                'These controls change retrieval and calculation',
              )}
            </strong>
          </legend>

        <div className="research-controls__primary-grid">
          <label>
            <span>{text('公司', 'Company')}</span>
            <select
              aria-label="Company"
              onChange={(event) => {
                update({
                  companyCodes: event.target.value
                    ? [event.target.value]
                    : [],
                })
              }}
              value={filters.companyCodes[0] ?? ''}
            >
              <option value="">{text('自动识别', 'Auto detect')}</option>
              <option value="AAPL">AAPL · Apple</option>
              <option value="NVDA">NVDA · NVIDIA</option>
            </select>
          </label>

          <label>
            <span>{text('截止日期', 'As-Of')}</span>
            <input
              aria-label="As-Of"
              max={filters.dateTo ?? undefined}
              min={filters.dateFrom ?? undefined}
              onChange={(event) => {
                update({ asOf: event.target.value || null })
              }}
              type="date"
              value={filters.asOf ?? ''}
            />
          </label>

          <div className="research-controls__window">
            <span>{text('事件窗口', 'Event window')}</span>
            <div aria-label="Event window presets">
              {WINDOW_PRESETS.map((window) => (
                <button
                  aria-pressed={filters.windowSessions === window}
                  key={window}
                  onClick={() => {
                    update({ windowSessions: window })
                  }}
                  type="button"
                >
                  {window}D
                </button>
              ))}
              <label>
                <span className="sr-only">
                  {text('自定义事件窗口', 'Custom event window')}
                </span>
                <input
                  aria-label={text('自定义事件窗口', 'Custom event window')}
                  inputMode="numeric"
                  max={20}
                  min={1}
                  onChange={(event) => {
                    const value = Number(event.target.value)
                    update({
                      windowSessions:
                        Number.isInteger(value) && value >= 1 && value <= 20
                          ? value
                          : null,
                    })
                  }}
                  type="number"
                  value={filters.windowSessions ?? ''}
                />
              </label>
            </div>
          </div>
        </div>

          <details className="research-controls__advanced">
            <summary>
              <span>{text('高级条件', 'Advanced filters')}</span>
              <small>
                {text(
                  '事件、基准、日期与文档',
                  'Event, benchmark, dates, and document type',
                )}
              </small>
            </summary>
            <div className="research-controls__advanced-grid">
            <label>
              <span>{text('事件', 'Event')}</span>
              <select
                aria-label="Event type"
                onChange={(event) => {
                  update({
                    eventTypes: event.target.value
                      ? [event.target.value]
                      : [],
                  })
                }}
                value={filters.eventTypes[0] ?? ''}
              >
                <option value="">{text('自动判断', 'Router decides')}</option>
                <option value="share_repurchase">
                  {text('股票回购', 'Share repurchase')}
                </option>
              </select>
            </label>

            <label>
              <span>{text('基准', 'Benchmark')}</span>
              <select
                aria-label="Benchmark"
                onChange={(event) => {
                  update({ benchmark: event.target.value || null })
                }}
                value={filters.benchmark ?? ''}
              >
                <option value="">{text('公司默认', 'Company default')}</option>
                <option value="SPY">SPY</option>
                <option value="XLK">XLK</option>
                <option value="SOXX">SOXX</option>
              </select>
            </label>

            <label>
              <span>{text('开始日期', 'Date from')}</span>
              <input
                aria-label="Date from"
                max={filters.dateTo ?? undefined}
                onChange={(event) => {
                  update({ dateFrom: event.target.value || null })
                }}
                type="date"
                value={filters.dateFrom ?? ''}
              />
            </label>

            <label>
              <span>{text('结束日期', 'Date to')}</span>
              <input
                aria-label="Date to"
                min={filters.dateFrom ?? undefined}
                onChange={(event) => {
                  update({ dateTo: event.target.value || null })
                }}
                type="date"
                value={filters.dateTo ?? ''}
              />
            </label>

            <label>
              <span>{text('文档类型', 'Document type')}</span>
              <select
                aria-label="Document type"
                onChange={(event) => {
                  update({
                    documentTypes: event.target.value
                      ? [event.target.value]
                      : [],
                  })
                }}
                value={filters.documentTypes[0] ?? ''}
              >
                <option value="">10-K + 10-Q</option>
                <option value="10-K">10-K</option>
                <option value="10-Q">10-Q</option>
              </select>
            </label>
            </div>
          </details>
        </fieldset>
      </details>

      <div className="agent-query-action">
        <div id="agent-query-contract">
          <span>{text('执行方式', 'Execution')}</span>
          <strong>
            {text(
              '问题 + 条件 → 可恢复任务 → 验证后答案',
              'Question + scope → durable task → validated answer',
            )}
          </strong>
        </div>
        <button
          disabled={pending || disabled || !query.trim()}
          type="submit"
        >
          {pending
            ? text('正在创建任务…', 'Creating task…')
            : text('开始研究', 'Start research')}
        </button>
      </div>
    </form>
  )
}
