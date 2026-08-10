import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { CorrectionComparisonViewer } from './CorrectionComparisonViewer'
import { CorrectionTimeline } from './CorrectionTimeline'
import { useLocale } from '../../app/localeContext'
import {
  CorrectionApiError,
  type CorrectionEvidenceDetail,
  type CorrectionQueryRequest,
  fetchCorrectionFoundation,
  runCorrectionQuery,
} from './correctionApi'

const GOODWILL =
  'financials.goodwill_impairment.three_months_ended_2023_09_30'
const REVENUE = 'financials.revenue.three_months_ended_2023_09_30'

const EXAMPLES: Array<{
  id: string
  label: readonly [string, string]
  query: readonly [string, string]
  asOf: string
  fieldPath: string
}> = [
  {
    id: 'original-only',
    label: ['仅看原始披露', 'Original only'],
    query: [
      '截至 2023-12-31，TransUnion 报告的商誉减值是多少？',
      'As of 2023-12-31, what goodwill impairment did TransUnion report?',
    ],
    asOf: '2023-12-31',
    fieldPath: GOODWILL,
  },
  {
    id: 'correction-adopted',
    label: ['采用更正值', 'Correction adopted'],
    query: [
      '截至 2024-02-01，TransUnion Q3 2023 商誉减值的有效值是多少？',
      "As of 2024-02-01, what was the effective value of TransUnion's Q3 2023 goodwill impairment?",
    ],
    asOf: '2024-02-01',
    fieldPath: GOODWILL,
  },
  {
    id: 'unchanged-revenue',
    label: ['未变更营收', 'Unchanged revenue'],
    query: [
      '更正发布后，TransUnion Q3 2023 revenue 是否仍可引用原始 10-Q？',
      "After the correction, can TransUnion's Q3 2023 revenue still cite the original 10-Q?",
    ],
    asOf: '2024-02-01',
    fieldPath: REVENUE,
  },
  {
    id: 'later-confirmation',
    label: ['后续确认', 'Later confirmation'],
    query: [
      '截至 2024-10-25，后续 Filing 确认的 Q3 2023 商誉减值是多少？',
      'As of 2024-10-25, what Q3 2023 goodwill impairment was confirmed by the later filing?',
    ],
    asOf: '2024-10-25',
    fieldPath: GOODWILL,
  },
  {
    id: 'need-as-of',
    label: ['需要 As-Of', 'Need As-Of'],
    query: [
      'TransUnion 2023 年第三季度商誉减值更正',
      'TransUnion Q3 2023 goodwill impairment correction',
    ],
    asOf: '',
    fieldPath: GOODWILL,
  },
  {
    id: 'before-first-source',
    label: ['早于首份来源', 'Before first source'],
    query: [
      '截至 2023-10-23，TransUnion Q3 2023 商誉减值是多少？',
      "As of 2023-10-23, what was TransUnion's Q3 2023 goodwill impairment?",
    ],
    asOf: '2023-10-23',
    fieldPath: GOODWILL,
  },
]

export function CorrectionResearchWorkbench() {
  const { locale, text } = useLocale()
  const [searchParams, setSearchParams] = useSearchParams()
  const routeState = searchParams.toString()
  const [query, setQuery] = useState(() =>
    searchParams.get('q') ?? text(EXAMPLES[1].query[0], EXAMPLES[1].query[1]),
  )
  const [asOf, setAsOf] = useState(
    searchParams.get('asOf') ?? EXAMPLES[1].asOf,
  )
  const [fieldPath, setFieldPath] = useState(
    searchParams.get('field') ?? EXAMPLES[1].fieldPath,
  )
  const [selectedSecondaryEvidenceId, setSelectedSecondaryEvidenceId] =
    useState<string | null>(null)
  const submittedRequest = useMemo(
    () => requestFromRoute(new URLSearchParams(routeState)),
    [routeState],
  )

  const foundationQuery = useQuery({
    queryKey: ['correction-foundation'],
    queryFn: fetchCorrectionFoundation,
    staleTime: Number.POSITIVE_INFINITY,
  })
  const resultQuery = useQuery({
    queryKey: ['correction-query', submittedRequest],
    queryFn: () => {
      if (!submittedRequest) {
        throw new CorrectionApiError('尚未提交更正查询。')
      }
      return runCorrectionQuery(submittedRequest)
    },
    enabled: submittedRequest !== null,
    retry: false,
  })

  const response = resultQuery.data
  const resolution = response?.resolution ?? null
  const oldEvidence = useMemo(
    () =>
      findEvidence(
        resolution?.evidence ?? [],
        resolution?.comparison.oldEvidenceId ?? null,
      ),
    [resolution],
  )
  const secondaryEvidence = useMemo(() => {
    if (!resolution) {
      return null
    }
    const requested = findEvidence(
      resolution.evidence,
      selectedSecondaryEvidenceId,
    )
    if (requested) {
      return requested
    }
    const corrected = findEvidence(
      resolution.evidence,
      resolution.comparison.correctedEvidenceId,
    )
    if (corrected) {
      return corrected
    }
    return (
      resolution.evidence.find(
        (evidence) =>
          evidence.documentRole !== 'ORIGINAL' &&
          evidence.evidenceId !== oldEvidence?.evidenceId,
      ) ?? null
    )
  }, [oldEvidence?.evidenceId, resolution, selectedSecondaryEvidenceId])
  const secondaryOptions = useMemo(
    () =>
      (resolution?.evidence ?? []).filter(
        (evidence) =>
          evidence.evidenceId !== oldEvidence?.evidenceId &&
          evidence.documentRole !== 'ORIGINAL',
      ),
    [oldEvidence?.evidenceId, resolution],
  )

  useEffect(() => {
    document.title = 'AlphaLens · Correction-Aware Temporal RAG'
    return () => {
      document.title = 'AlphaLens · Evidence Research Workbench'
    }
  }, [])

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    writeRoute(setSearchParams, { query, asOf, fieldPath })
  }
  const applyExample = (example: (typeof EXAMPLES)[number]) => {
    const exampleQuery =
      locale === 'zh-CN' ? example.query[0] : example.query[1]
    setQuery(exampleQuery)
    setAsOf(example.asOf)
    setFieldPath(example.fieldPath)
    writeRoute(setSearchParams, {
      query: exampleQuery,
      asOf: example.asOf,
      fieldPath: example.fieldPath,
    })
  }
  const errorMessage = resultQuery.isError
    ? resultQuery.error instanceof CorrectionApiError
      ? resultQuery.error.message
      : text(
          '更正时间线请求失败，请确认 API 已启动。',
          'The correction timeline request failed. Confirm that the API is running.',
        )
    : null

  return (
    <div className="correction-workbench">
      <section
        className="correction-hero"
        aria-labelledby="correction-research-title"
      >
        <div className="correction-hero__thesis">
          <p className="eyebrow">M19 / correction-aware temporal RAG</p>
          <h1 id="correction-research-title">
            {text('更正不是覆盖，', 'A correction is not an overwrite,')}
            <span>
              {text(
                '而是一条字段级版本证据链。',
                ' but a field-level evidence chain across versions.',
              )}
            </span>
          </h1>
          <p>
            {text(
              'AlphaLens 先按 As-Of 冻结当时可见的 Filing，再解析 CORRECTS、SUPPLEMENTS 与字段级有效值。原始文档不会因为一个字段被修正就整份失效；相同优先级的冲突值也不会按数组顺序静默合并。',
              'AlphaLens freezes the filings visible at the As-Of date, then resolves CORRECTS, SUPPLEMENTS, and field-level effective values. An original document stays usable unless a field or document is explicitly superseded; equal-priority conflicts are never merged by array order.',
            )}
          </p>

          <div className="correction-hero__foundation">
            <div>
              <span>Real source chain</span>
              <strong>
                {foundationQuery.data
                  ? `${foundationQuery.data.documentCount} filings`
                  : 'verifying'}
              </strong>
            </div>
            <div>
              <span>Frozen Eval</span>
              <strong>
                {foundationQuery.data
                  ? `${foundationQuery.data.aggregate.passedCaseCount}/${foundationQuery.data.aggregate.caseCount}`
                  : 'verifying'}
              </strong>
            </div>
            <div>
              <span>Future leakage</span>
              <strong>
                {foundationQuery.data
                  ? `${foundationQuery.data.aggregate.futureLeakageRate}`
                  : 'verifying'}
              </strong>
            </div>
            <div>
              <span>Answer model</span>
              <strong>disabled</strong>
            </div>
          </div>
        </div>

        <form className="correction-console" onSubmit={submit}>
          <div className="correction-console__heading">
            <span>As-Of interrogator</span>
            <code>TRU · 2023-Q3 · deterministic</code>
          </div>

          <label>
            Correction question
            <textarea
              aria-label="Correction question"
              onChange={(event) => {
                setQuery(event.target.value)
              }}
              rows={4}
              value={query}
            />
          </label>

          <div className="correction-console__controls">
            <label>
              As-Of
              <input
                aria-label="Correction As-Of"
                onChange={(event) => {
                  setAsOf(event.target.value)
                }}
                type="date"
                value={asOf}
              />
            </label>
            <label>
              Audited field
              <select
                aria-label="Correction audited field"
                onChange={(event) => {
                  setFieldPath(event.target.value)
                }}
                value={fieldPath}
              >
                {(foundationQuery.data?.acceptedFields ?? []).map(
                  (field) => (
                    <option key={field.fieldPath} value={field.fieldPath}>
                      {field.fieldLabel} · {field.correctionKind}
                    </option>
                  ),
                )}
                {!foundationQuery.data ? (
                  <>
                    <option value={GOODWILL}>Goodwill impairment</option>
                    <option value={REVENUE}>Revenue</option>
                  </>
                ) : null}
              </select>
            </label>
          </div>

          <div
            className="correction-console__examples"
            aria-label="Correction query examples"
          >
            {EXAMPLES.map((example) => (
              <button
                key={example.id}
                onClick={() => {
                  applyExample(example)
                }}
                type="button"
              >
                {text(example.label[0], example.label[1])}
              </button>
            ))}
          </div>

          <div className="correction-console__action">
            <div>
              <span>Execution boundary</span>
              <strong>1 company · 1 period · 5 audited fields</strong>
            </div>
            <button
              disabled={query.trim().length < 8 || resultQuery.isFetching}
              type="submit"
            >
              {resultQuery.isFetching
                ? text('正在解析版本…', 'Resolving versions…')
                : text('解析 As-Of 有效值', 'Resolve As-Of value')}
            </button>
          </div>

          {errorMessage ? (
            <div className="correction-console__error" role="alert">
              <strong>Query rejected</strong>
              <p>{errorMessage}</p>
            </div>
          ) : null}
        </form>
      </section>

      {!response ? (
        <CorrectionEmptyState isLoading={resultQuery.isFetching} />
      ) : response.status === 'NEEDS_CLARIFICATION' ? (
        <CorrectionClarification message={response.message} />
      ) : resolution ? (
        <section className="correction-result" aria-label="Correction result">
          <header className="correction-result__status">
            <div>
              <span data-status={response.status}>{response.status}</span>
              <strong>{response.message}</strong>
            </div>
            <code>{response.traceId}</code>
          </header>

          <section className="correction-route-ledger">
            <div>
              <span>Company</span>
              <strong>{response.routing.companyCode}</strong>
              <small>{response.routing.companySource}</small>
            </div>
            <div>
              <span>Report period</span>
              <strong>{response.routing.reportPeriod}</strong>
              <small>{response.routing.reportPeriodSource}</small>
            </div>
            <div>
              <span>Field</span>
              <strong>{response.routing.fieldLabel}</strong>
              <small>{response.routing.fieldSource}</small>
            </div>
            <div>
              <span>As-Of</span>
              <strong>{response.routing.requestedAsOf ?? 'missing'}</strong>
              <small>{response.routing.asOfSource}</small>
            </div>
          </section>

          <CorrectionTimeline
            documents={resolution.documents}
            relations={resolution.relations}
            requestedAsOf={resolution.requestedAsOf}
          />

          <CorrectionValueLedger
            responseStatus={response.status}
            resolution={resolution}
          />

          {secondaryOptions.length > 0 ? (
            <nav
              className="correction-evidence-rail"
              aria-label="Comparison evidence selector"
            >
              <div>
                <span>Right-hand Evidence</span>
                <strong>
                  {text(
                    '切换 Amendment 与后续确认',
                    'Switch between amendments and later confirmations',
                  )}
                </strong>
              </div>
              {secondaryOptions.map((evidence) => (
                <button
                  aria-pressed={
                    evidence.evidenceId === secondaryEvidence?.evidenceId
                  }
                  key={evidence.evidenceId}
                  onClick={() => {
                    setSelectedSecondaryEvidenceId(evidence.evidenceId)
                  }}
                  type="button"
                >
                  <span>{evidence.documentRole}</span>
                  <strong>PDF {evidence.pageNumber}</strong>
                  <small>{evidence.evidenceId.replace('evidence_tru_', '')}</small>
                </button>
              ))}
            </nav>
          ) : null}

          <CorrectionComparisonViewer
            comparisonEvidence={secondaryEvidence}
            comparisonLabel={comparisonLabel(secondaryEvidence)}
            originalEvidence={oldEvidence}
          />

          <section className="correction-boundary-grid">
            <article>
              <span>Policy boundary</span>
              <strong>FIELD_LEVEL ≠ DOCUMENT_LEVEL</strong>
              <p>
                {text(
                  'CORRECTS 只修改被明确列出的字段。原始 10-Q 的其他内容仍然可引用，除非存在 DOCUMENT_LEVEL SUPERSEDES。',
                  'CORRECTS changes only explicitly listed fields. Other parts of the original 10-Q remain citable unless DOCUMENT_LEVEL SUPERSEDES exists.',
                )}
              </p>
            </article>
            <article>
              <span>Conflict boundary</span>
              <strong>NO SILENT MERGE</strong>
              <p>
                {text(
                  '冻结 Eval 已覆盖同等有效但数值冲突的更正；此时状态为 CONFLICTED，adopted value 必须为空。',
                  'The frozen Eval covers equally valid but numerically conflicting corrections; the state becomes CONFLICTED and no adopted value is allowed.',
                )}
              </p>
            </article>
            <article>
              <span>Generation boundary</span>
              <strong>NO ANSWER MODEL</strong>
              <p>
                {text(
                  '数值、关系、页面、Block、Quote 与 BBox 均来自服务端冻结制品；浏览器不从自然语言中重建定位信息。',
                  'Values, relations, pages, Blocks, Quotes, and BBoxes come from frozen server artifacts; the browser never reconstructs locators from natural language.',
                )}
              </p>
            </article>
          </section>
        </section>
      ) : null}
    </div>
  )
}

function CorrectionValueLedger({
  responseStatus,
  resolution,
}: {
  responseStatus: 'NO_DOCUMENT' | 'RESOLVED' | 'CONFLICTED'
  resolution: NonNullable<
    Awaited<ReturnType<typeof runCorrectionQuery>>['resolution']
  >
}) {
  const comparison = resolution.comparison
  return (
    <section
      className="correction-value-ledger"
      data-status={responseStatus}
      aria-label="Correction old new adopted values"
    >
      <header>
        <div>
          <span>Field redline</span>
          <strong>{comparison.fieldLabel}</strong>
        </div>
        <code>{comparison.unit}</code>
      </header>
      <div className="correction-value-ledger__values">
        <article data-value="old">
          <span>As reported</span>
          <strong>{formatValue(comparison.oldValue)}</strong>
          <small>{comparison.oldEvidenceId ?? 'no source at cutoff'}</small>
        </article>
        <i aria-hidden="true">→</i>
        <article data-value="corrected">
          <span>Explicit correction</span>
          <strong>{formatValue(comparison.correctedValue)}</strong>
          <small>
            {comparison.correctedValue === null
              ? resolution.preservedUnchangedFields.some(
                  (field) => field.fieldPath === comparison.fieldPath,
                )
                ? 'outside explicit correction scope'
                : 'not available at cutoff'
              : `adjustment ${formatValue(comparison.adjustment)}`}
          </small>
        </article>
        <i aria-hidden="true">→</i>
        <article data-value="adopted">
          <span>Adopted as-of</span>
          <strong>{formatValue(comparison.adoptedValue)}</strong>
          <small>{comparison.valueSource}</small>
        </article>
      </div>
      <div className="correction-value-ledger__explanation">
        <p>{comparison.rationale}</p>
        <dl>
          <div>
            <dt>Field-level correction</dt>
            <dd>{String(resolution.fieldLevelCorrectionApplied)}</dd>
          </div>
          <div>
            <dt>Document supersession</dt>
            <dd>{String(resolution.documentLevelSupersessionApplied)}</dd>
          </div>
          <div>
            <dt>No silent merge</dt>
            <dd>{String(resolution.noSilentMerge)}</dd>
          </div>
          <div>
            <dt>Confirmation Evidence</dt>
            <dd>{comparison.confirmationEvidenceIds.length}</dd>
          </div>
        </dl>
      </div>

      {resolution.preservedUnchangedFields.length > 0 ? (
        <div className="correction-value-ledger__preserved">
          <span>Unchanged original field preserved</span>
          {resolution.preservedUnchangedFields.map((field) => (
            <article key={field.fieldPath}>
              <strong>
                {field.fieldLabel} · {formatValue(field.value)}
              </strong>
              <p>{field.rationale}</p>
              <code>{field.evidenceId}</code>
            </article>
          ))}
        </div>
      ) : null}

      {resolution.conflicts.length > 0 ? (
        <div className="correction-value-ledger__conflicts" role="alert">
          <strong>Conflicting candidates — no value adopted</strong>
          {resolution.conflicts.map((conflict) => (
            <code key={conflict.correctionId}>
              {conflict.correctionId}: {formatValue(conflict.value)}
            </code>
          ))}
        </div>
      ) : null}
    </section>
  )
}

function CorrectionEmptyState({ isLoading }: { isLoading: boolean }) {
  const { text } = useLocale()
  return (
    <section className="correction-empty" aria-label="Correction query idle">
      <span>{isLoading ? 'RESOLVING' : 'VERSION TAPE ARMED'}</span>
      <div>
        <strong>
          {isLoading
            ? text('正在冻结 As-Of 文档范围…', 'Freezing the As-Of document scope…')
            : text(
                '选择一个时间截面，查看原值如何成为更正后的有效值。',
                'Choose a time slice to see how the reported value becomes effective.',
              )}
        </strong>
        <p>
          {text(
            '推荐从 Correction adopted 开始，再切换 Original only、Unchanged revenue 与 Later confirmation 对比边界。',
            'Start with Correction adopted, then compare Original only, Unchanged revenue, and Later confirmation.',
          )}
        </p>
      </div>
    </section>
  )
}

function CorrectionClarification({ message }: { message: string }) {
  return (
    <section className="correction-clarification" role="status">
      <span>AS-OF REQUIRED</span>
      <div>
        <strong>系统没有猜测“当前”日期。</strong>
        <p>{message}</p>
      </div>
    </section>
  )
}

function writeRoute(
  setSearchParams: ReturnType<typeof useSearchParams>[1],
  value: { query: string; asOf: string; fieldPath: string },
) {
  const next = new URLSearchParams()
  next.set('q', value.query.trim())
  if (value.asOf) {
    next.set('asOf', value.asOf)
  }
  next.set('field', value.fieldPath)
  setSearchParams(next)
}

function requestFromRoute(
  route: URLSearchParams,
): CorrectionQueryRequest | null {
  const routeQuery = route.get('q')
  if (!routeQuery) {
    return null
  }
  const routeAsOf = route.get('asOf') ?? ''
  return {
    query: routeQuery,
    asOf: routeAsOf || null,
    companyCode: 'TRU',
    reportPeriod: '2023-Q3',
    fieldPath: route.get('field') ?? GOODWILL,
  }
}

function findEvidence(
  evidence: CorrectionEvidenceDetail[],
  evidenceId: string | null,
) {
  if (!evidenceId) {
    return null
  }
  return evidence.find((value) => value.evidenceId === evidenceId) ?? null
}

function comparisonLabel(evidence: CorrectionEvidenceDetail | null) {
  if (!evidence) {
    return 'Correction filing'
  }
  return evidence.documentRole === 'SUPPLEMENT'
    ? 'Later confirmation'
    : 'Correction filing'
}

function formatValue(value: string | null) {
  if (value === null) {
    return '—'
  }
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) {
    return value
  }
  return `${numeric < 0 ? '−' : ''}$${Math.abs(numeric).toFixed(1)}m`
}
