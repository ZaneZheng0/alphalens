import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { MultimodalPdfViewer } from './MultimodalPdfViewer'
import { useLocale } from '../../app/localeContext'
import {
  fetchMultimodalFoundation,
  MultimodalApiError,
  type MultimodalQueryRequest,
  type MultimodalQueryResponse,
  runMultimodalQuery,
} from './multimodalApi'

const SERIES = [
  { key: 'apple_inc', label: 'Apple Inc.' },
  { key: 'sp500_index', label: 'S&P 500 Index' },
  {
    key: 'dow_jones_us_technology_supersector_index',
    label: 'Dow Jones U.S. Technology',
  },
] as const

const EXAMPLES: Array<{
  label: string
  query: string
  period: string
  seriesKeys: string[]
  predictionRequested: boolean
}> = [
  {
    label: 'Chart audited',
    query:
      'What does the stock performance chart show for September 2024?',
    period: 'September 2024',
    seriesKeys: SERIES.map((value) => value.key),
    predictionRequested: false,
  },
  {
    label: 'Table evidence',
    query: 'Return the exact September 2024 values for all three series.',
    period: 'September 2024',
    seriesKeys: SERIES.map((value) => value.key),
    predictionRequested: false,
  },
  {
    label: 'Text only',
    query:
      'What warning accompanies the historical performance disclosure?',
    period: '',
    seriesKeys: [],
    predictionRequested: false,
  },
  {
    label: 'Visual failure',
    query: "Use the chart to predict Apple's September 2025 value.",
    period: 'September 2025',
    seriesKeys: ['apple_inc'],
    predictionRequested: true,
  },
]

export function MultimodalEvidenceWorkbench() {
  const { text } = useLocale()
  const [searchParams, setSearchParams] = useSearchParams()
  const routeState = searchParams.toString()
  const routeRequest = useMemo(
    () => requestFromRoute(new URLSearchParams(routeState)),
    [routeState],
  )
  const defaultExample = EXAMPLES[0]
  const [query, setQuery] = useState(
    searchParams.get('q') ?? defaultExample.query,
  )
  const [period, setPeriod] = useState(
    searchParams.get('period') ?? defaultExample.period,
  )
  const [seriesKeys, setSeriesKeys] = useState<string[]>(
    parseSeries(searchParams.get('series')) ?? defaultExample.seriesKeys,
  )
  const [predictionRequested, setPredictionRequested] = useState(
    searchParams.get('prediction') === 'true',
  )

  const foundationQuery = useQuery({
    queryKey: ['multimodal-foundation'],
    queryFn: fetchMultimodalFoundation,
    staleTime: Number.POSITIVE_INFINITY,
  })
  const resultQuery = useQuery({
    queryKey: ['multimodal-query', routeRequest],
    queryFn: () => {
      if (!routeRequest) {
        throw new MultimodalApiError(
          text(
            '尚未提交多模态证据查询。',
            'No multimodal evidence query has been submitted.',
          ),
        )
      }
      return runMultimodalQuery(routeRequest)
    },
    enabled: routeRequest !== null,
    retry: false,
  })

  useEffect(() => {
    document.title = 'AlphaLens · Selective Multimodal Evidence'
    return () => {
      document.title = 'AlphaLens · Evidence Research Workbench'
    }
  }, [])

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    writeRoute(setSearchParams, {
      query,
      period,
      seriesKeys,
      predictionRequested,
    })
  }
  const applyExample = (example: (typeof EXAMPLES)[number]) => {
    setQuery(example.query)
    setPeriod(example.period)
    setSeriesKeys(example.seriesKeys)
    setPredictionRequested(example.predictionRequested)
    writeRoute(setSearchParams, example)
  }
  const toggleSeries = (seriesKey: string) => {
    setSeriesKeys((current) =>
      current.includes(seriesKey)
        ? current.filter((value) => value !== seriesKey)
        : [...current, seriesKey],
    )
  }
  const errorMessage = resultQuery.isError
    ? resultQuery.error instanceof MultimodalApiError
      ? resultQuery.error.message
      : text(
          '多模态证据请求失败，请确认 API 与制品存储已启动。',
          'The multimodal evidence request failed. Confirm that the API and artifact store are running.',
        )
    : null

  return (
    <div className="multimodal-workbench">
      <section
        className="multimodal-hero"
        aria-labelledby="multimodal-title"
      >
        <div className="multimodal-hero__thesis">
          <p className="eyebrow">M20 / selective multimodal evidence</p>
          <h1 id="multimodal-title">
            {text('先读文字，', 'Read the text first,')}
            <span>
              {text(
                '只有图表增加证据时才点亮这一页。',
                ' then light up this page only when a chart adds evidence.',
              )}
            </span>
          </h1>
          <p>
            {text(
              'AlphaLens 不为整份 PDF 建视觉索引。文本路径先定位一个页面；只有图表、扫描页、低文本质量或表格结构不足时，才渲染目标区域并保留一次视觉调用预算。所有数字最终必须落回同页权威表格 Cell。',
              'AlphaLens does not build a visual index for every PDF page. The text path locates one page first; only charts, scans, low text quality, or incomplete table structure trigger a bounded visual call. Every number must land on an authoritative Cell on the same page.',
            )}
          </p>

          <div className="multimodal-hero__foundation">
            <div>
              <span>Frozen Eval</span>
              <strong>
                {foundationQuery.data
                  ? `${foundationQuery.data.aggregate.passedCaseCount}/${foundationQuery.data.aggregate.caseCount}`
                  : 'verifying'}
              </strong>
            </div>
            <div>
              <span>Target page</span>
              <strong>
                {foundationQuery.data
                  ? `PDF ${foundationQuery.data.targetPageIndexes[0] + 1}`
                  : 'verifying'}
              </strong>
            </div>
            <div>
              <span>Visual calls</span>
              <strong>≤ 1</strong>
            </div>
            <div>
              <span>Real VLM</span>
              <strong>disabled</strong>
            </div>
          </div>
        </div>

        <form className="multimodal-console" onSubmit={submit}>
          <div className="multimodal-console__heading">
            <span>Evidence light table</span>
            <code>APPLE · 2024 10-K · PDF 23</code>
          </div>

          <label>
            Evidence question
            <textarea
              aria-label="Multimodal evidence question"
              onChange={(event) => {
                setQuery(event.target.value)
              }}
              rows={4}
              value={query}
            />
          </label>

          <div className="multimodal-console__controls">
            <label>
              Requested period
              <select
                aria-label="Multimodal requested period"
                onChange={(event) => {
                  setPeriod(event.target.value)
                }}
                value={period}
              >
                <option value="">Text disclosure only</option>
                <option value="September 2023">September 2023</option>
                <option value="September 2024">September 2024</option>
                <option value="September 2025">September 2025 · unsupported</option>
              </select>
            </label>
            <label className="multimodal-console__prediction">
              <input
                checked={predictionRequested}
                onChange={(event) => {
                  setPredictionRequested(event.target.checked)
                }}
                type="checkbox"
              />
              Prediction request
              <small>must abstain</small>
            </label>
          </div>

          <fieldset className="multimodal-console__series">
            <legend>Audited chart series</legend>
            {SERIES.map((series) => (
              <label key={series.key}>
                <input
                  checked={seriesKeys.includes(series.key)}
                  onChange={() => {
                    toggleSeries(series.key)
                  }}
                  type="checkbox"
                />
                <span>{series.label}</span>
              </label>
            ))}
          </fieldset>

          <div
            className="multimodal-console__examples"
            aria-label="Multimodal query examples"
          >
            {EXAMPLES.map((example) => (
              <button
                key={example.label}
                onClick={() => {
                  applyExample(example)
                }}
                type="button"
              >
                {example.label}
              </button>
            ))}
          </div>

          <div className="multimodal-console__action">
            <div>
              <span>Execution boundary</span>
              <strong>text-first → one page → one call → exact Cell</strong>
            </div>
            <button
              disabled={query.trim().length < 3 || resultQuery.isFetching}
              type="submit"
            >
              {resultQuery.isFetching
                ? text('正在核验视觉证据…', 'Verifying visual evidence…')
                : text('运行选择性视觉核验', 'Run selective visual verification')}
            </button>
          </div>

          {errorMessage ? (
            <div className="multimodal-console__error" role="alert">
              <strong>Query unavailable</strong>
              <p>{errorMessage}</p>
            </div>
          ) : null}
        </form>
      </section>

      {resultQuery.data ? (
        <MultimodalResult
          foundation={foundationQuery.data ?? null}
          response={resultQuery.data}
        />
      ) : (
        <MultimodalEmptyState isLoading={resultQuery.isFetching} />
      )}
    </div>
  )
}

function MultimodalResult({
  foundation,
  response,
}: {
  foundation: Awaited<ReturnType<typeof fetchMultimodalFoundation>> | null
  response: MultimodalQueryResponse
}) {
  const { text } = useLocale()
  const chartArtifact = response.artifacts.find(
    (value) => value.artifactType === 'chart',
  )
  const tableArtifact = response.artifacts.find(
    (value) => value.artifactType === 'table',
  )
  const visualActive = response.status === 'VERIFIED'

  return (
    <section
      className="multimodal-result"
      data-status={response.status}
      aria-label="Selective multimodal result"
    >
      <header className="multimodal-result__status">
        <div>
          <span>{response.status}</span>
          <strong>{response.message}</strong>
        </div>
        <code>{response.traceId}</code>
      </header>

      <section className="multimodal-trigger-rail" aria-label="Text-first trigger trace">
        <div>
          <span>Text-first</span>
          <strong>{response.routing.mode}</strong>
          <small>
            {response.routing.pageSignal.textCharacterCount} extracted chars
          </small>
        </div>
        <div>
          <span>Trigger reasons</span>
          <strong>
            {response.routing.reasonCodes.length > 0
              ? response.routing.reasonCodes.join(' + ')
              : 'NONE'}
          </strong>
          <small>server policy</small>
        </div>
        <div>
          <span>Target</span>
          <strong>
            {response.routing.targetPageIndexes.length > 0
              ? `PDF ${response.routing.targetPageIndexes[0] + 1}`
              : 'TEXT EVIDENCE'}
          </strong>
          <small>one page max</small>
        </div>
        <div>
          <span>Provider calls</span>
          <strong>
            {response.routing.visualCallCount}/{response.routing.visualCallBudget}
          </strong>
          <small>{response.provider.providerKind}</small>
        </div>
      </section>

      <section
        className="multimodal-lightbox"
        data-active={visualActive}
        aria-label="Chart and validated table cells"
      >
        <figure className="multimodal-lightbox__chart">
          <header>
            <div>
              <span>Targeted chart Artifact</span>
              <strong>{response.chart.title}</strong>
            </div>
            <code>{chartArtifact?.artifactId ?? 'not selected'}</code>
          </header>
          {chartArtifact?.contentAvailable ? (
            <div className="multimodal-lightbox__image">
              <img
                alt="Apple 2024 cumulative total return chart"
                src={chartArtifact.contentUrl}
              />
              <span data-corner="tl">0,0</span>
              <span data-corner="br">1,1</span>
            </div>
          ) : (
            <div className="multimodal-lightbox__unavailable">
              <span>ARTIFACT UNAVAILABLE</span>
              <strong>图表 PNG 当前不可读取。</strong>
            </div>
          )}
          <figcaption>
            <span>{response.chart.subtitle}</span>
            <div className="multimodal-lightbox__legend">
              {response.chart.series.map((series) => (
                <span key={series.seriesKey} data-style={series.legendStyle}>
                  <i />
                  {series.label}
                </span>
              ))}
            </div>
          </figcaption>
        </figure>

        <div className="multimodal-lightbox__validation">
          <header>
            <div>
              <span>Numeric validation ledger</span>
              <strong>
                {response.inspection.status === 'VERIFIED'
                  ? 'Every value lands on one accepted Cell'
                  : 'No unverified number leaves the boundary'}
              </strong>
            </div>
            <code>{response.inspection.status}</code>
          </header>

          {response.inspection.numericValues.length > 0 ? (
            <div className="multimodal-value-stack">
              {response.inspection.numericValues.map((value) => (
                <article key={value.datumId}>
                  <div>
                    <span>{value.seriesLabel}</span>
                    <small>{value.periodLabel}</small>
                  </div>
                  <strong>${value.value}</strong>
                  <code>
                    row {value.rowIndex + 1} · col {value.columnIndex} · CELL MATCH
                  </code>
                </article>
              ))}
            </div>
          ) : (
            <div className="multimodal-fallback-card">
              <span>
                {response.status === 'TEXT_ONLY'
                  ? 'VISUAL PATH NOT INVOKED'
                  : response.inspection.failureCode ?? 'ZERO VALIDATED VALUES'}
              </span>
              <strong>{response.inspection.message}</strong>
              <p>
                {text(
                  '文本 Evidence、原始 PDF 与服务端 Artifact 身份仍然保留；浏览器不会从截图猜测数字。',
                  'Text Evidence, the original PDF, and server-owned Artifact identity remain available; the browser never guesses numbers from a screenshot.',
                )}
              </p>
            </div>
          )}

          <dl className="multimodal-provider-ledger">
            <div>
              <dt>Provider</dt>
              <dd>{response.provider.profileId}</dd>
            </div>
            <div>
              <dt>Model called</dt>
              <dd>{String(response.inspection.modelCalled)}</dd>
            </div>
            <div>
              <dt>Real VLM</dt>
              <dd>{String(response.provider.realVlmEnabled)}</dd>
            </div>
            <div>
              <dt>Exact Cell validation</dt>
              <dd>{String(response.inspection.exactTableCellValidation)}</dd>
            </div>
          </dl>
        </div>
      </section>

      <section className="multimodal-table" aria-label="Authoritative chart table">
        <header>
          <div>
            <span>Authoritative table representation</span>
            <strong>{response.table.title}</strong>
          </div>
          <code>{tableArtifact?.artifactId}</code>
        </header>
        <div className="multimodal-table__scroller">
          <table>
            <caption>{response.table.unit}</caption>
            <thead>
              <tr>
                {response.table.headers.map((header) => (
                  <th key={header} scope="col">
                    {header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {response.table.rowLabels.map((label, rowIndex) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  {response.table.headers.slice(1).map((_, index) => {
                    const columnIndex = index + 1
                    const cell = response.table.cells.find(
                      (value) =>
                        value.rowIndex === rowIndex &&
                        value.columnIndex === columnIndex,
                    )
                    const selected = response.inspection.numericValues.some(
                      (value) => value.datumId === cell?.datumId,
                    )
                    return (
                      <td
                        data-selected={selected}
                        key={`${label}-${columnIndex}`}
                      >
                        {cell?.displayValue ?? '—'}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <details>
          <summary>查看服务端 Markdown 投影</summary>
          <pre>{response.table.markdown}</pre>
        </details>
      </section>

      <section className="multimodal-text-evidence" aria-label="Preserved text evidence">
        <header>
          <span>Text fallback never disappears</span>
          <strong>{response.textEvidence.length} server-owned Evidence blocks</strong>
        </header>
        <div>
          {response.textEvidence.map((evidence) => (
            <article key={evidence.evidenceId}>
              <span>E{evidence.pageNumber} · {evidence.sectionPath.join(' / ')}</span>
              <blockquote>{evidence.quote}</blockquote>
              <code>{evidence.blockId}</code>
            </article>
          ))}
        </div>
      </section>

      {chartArtifact ? (
        <MultimodalPdfViewer
          chartArtifact={chartArtifact}
          document={response.document}
        />
      ) : null}

      <section className="multimodal-audit-grid">
        <article>
          <span>Frozen Eval</span>
          <strong>
            {foundation
              ? `${foundation.aggregate.passedCaseCount}/${foundation.aggregate.caseCount} passed`
              : 'unavailable'}
          </strong>
          <p>
            {text(
              'Trigger precision/recall、页面、BBox、数值、失败拒答与调用上限均从冻结制品复现。',
              'Trigger precision/recall, pages, BBoxes, values, abstentions, and call limits are replayed from frozen artifacts.',
            )}
          </p>
        </article>
        <article>
          <span>Identity chain</span>
          <strong>Source → IR → Renderer → Artifact → PNG</strong>
          <p>
            {text(
              '页面截图没有进入视觉向量索引；对象键由完整 SHA-256 身份链决定。',
              'Page screenshots never enter the visual vector index; object keys are derived from the complete SHA-256 identity chain.',
            )}
          </p>
        </article>
        <article>
          <span>Generation boundary</span>
          <strong>REAL VLM OFF · ANSWER MODEL OFF</strong>
          <p>
            {text(
              '当前 Provider 只用于离线验收，不冒充真实视觉模型，也不生成预测数字。',
              'The current Provider is for offline acceptance only; it does not impersonate a real vision model or generate predicted numbers.',
            )}
          </p>
        </article>
      </section>
    </section>
  )
}

function MultimodalEmptyState({ isLoading }: { isLoading: boolean }) {
  const { text } = useLocale()
  return (
    <section className="multimodal-empty" aria-label="Multimodal query idle">
      <span>{isLoading ? 'VERIFYING' : 'LIGHT TABLE STANDBY'}</span>
      <strong>
        {isLoading
          ? text(
              '正在固定目标页、Artifact 与表格 Cell…',
              'Freezing the target page, Artifact, and table Cell…',
            )
          : text(
              '选择一个示例，观察视觉路径何时点亮、何时保持熄灭。',
              'Choose an example to see when the visual path lights up or stays off.',
            )}
      </strong>
      <p>
        {text(
          '推荐依次运行 Chart audited、Text only 与 Visual failure，对比调用预算和零核验结果边界。',
          'Run Chart audited, Text only, and Visual failure in sequence to compare call budgets and zero-verification boundaries.',
        )}
      </p>
    </section>
  )
}

function requestFromRoute(
  parameters: URLSearchParams,
): MultimodalQueryRequest | null {
  const query = parameters.get('q')?.trim()
  if (!query) {
    return null
  }
  const period = parameters.get('period')?.trim() || undefined
  const series = parseSeries(parameters.get('series')) ?? []
  return {
    query,
    ...(period ? { requestedPeriod: period } : {}),
    requestedSeriesKeys: series,
    predictionRequested: parameters.get('prediction') === 'true',
  }
}

function writeRoute(
  setSearchParams: ReturnType<typeof useSearchParams>[1],
  value: {
    query: string
    period: string
    seriesKeys: string[]
    predictionRequested: boolean
  },
) {
  const parameters = new URLSearchParams()
  parameters.set('q', value.query.trim())
  if (value.period) {
    parameters.set('period', value.period)
  }
  if (value.seriesKeys.length > 0) {
    parameters.set('series', value.seriesKeys.join(','))
  }
  if (value.predictionRequested) {
    parameters.set('prediction', 'true')
  }
  setSearchParams(parameters)
}

function parseSeries(value: string | null): string[] | null {
  if (value === null) {
    return null
  }
  const allowed = new Set<string>(SERIES.map((series) => series.key))
  return value
    .split(',')
    .map((series) => series.trim())
    .filter((series) => allowed.has(series))
}
