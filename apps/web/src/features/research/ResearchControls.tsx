import type {
  FormEvent,
  KeyboardEvent,
} from 'react'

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

  return (
    <form className="research-controls" onSubmit={handleSubmit}>
      <div className="research-controls__query">
        <div>
          <label htmlFor="agent-query">文档 + 行情联合研究问题</label>
          <span>Enter 运行 · Shift+Enter 换行</span>
        </div>
        <textarea
          aria-describedby="agent-query-contract"
          id="agent-query"
          onChange={(event) => {
            onChangeQuery(event.target.value)
          }}
          onKeyDown={handleQueryKeyDown}
          rows={5}
          value={query}
        />
      </div>

      <div className="agent-query-samples" aria-label="研究问题示例">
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

      <fieldset className="research-controls__fieldset" disabled={disabled}>
        <legend>
          <span>Research controls</span>
          <strong>约束检索与事件计算，而不是装饰标签</strong>
        </legend>

        <div className="research-controls__grid">
          <label>
            <span>Company</span>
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
              <option value="">Auto detect</option>
              <option value="AAPL">AAPL · Apple</option>
              <option value="NVDA">NVDA · NVIDIA</option>
            </select>
          </label>

          <label>
            <span>As-Of</span>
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

          <label>
            <span>Date from</span>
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
            <span>Date to</span>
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
            <span>Event type</span>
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
              <option value="">Router decides</option>
              <option value="share_repurchase">Share repurchase</option>
            </select>
          </label>

          <label>
            <span>Document type</span>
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

          <label>
            <span>Benchmark</span>
            <select
              aria-label="Benchmark"
              onChange={(event) => {
                update({ benchmark: event.target.value || null })
              }}
              value={filters.benchmark ?? ''}
            >
              <option value="">Company default</option>
              <option value="SPY">SPY</option>
              <option value="XLK">XLK</option>
              <option value="SOXX">SOXX</option>
            </select>
          </label>

          <div className="research-controls__window">
            <span>Event window</span>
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
                <span className="sr-only">自定义事件窗口</span>
                <input
                  aria-label="自定义事件窗口"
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
      </fieldset>

      <div className="agent-query-action">
        <div id="agent-query-contract">
          <span>Execution contract</span>
          <strong>Query + filters → normalized bundle → durable task</strong>
        </div>
        <button
          disabled={pending || disabled || !query.trim()}
          type="submit"
        >
          {pending ? '正在创建 Task…' : '运行受控研究任务'}
        </button>
      </div>
    </form>
  )
}
