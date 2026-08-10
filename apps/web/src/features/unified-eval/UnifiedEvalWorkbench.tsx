import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  type FormEvent,
  useEffect,
  useMemo,
  useState,
} from 'react'

import {
  createAdminSession,
  deleteAdminSession,
  fetchPerformanceAcceptance,
  fetchSecurityAcceptance,
  fetchSession,
  fetchUnifiedBadCases,
  fetchUnifiedCase,
  fetchUnifiedEvalSummary,
  readCsrfCookie,
  type EvalBadCaseNoteRequest,
  type SessionDetail,
  type UnifiedBadCaseFilters,
  type UnifiedCaseDetail,
  type UnifiedEvalSummaryDetail,
  UnifiedEvalApiError,
  updateBadCaseNote,
} from './unifiedEvalApi'
import { EngineeringAcceptancePanel } from './EngineeringAcceptancePanel'
import { useLocale } from '../../app/localeContext'

const SESSION_KEY = ['local-session'] as const

export function UnifiedEvalWorkbench() {
  const { text } = useLocale()
  const queryClient = useQueryClient()
  const [password, setPassword] = useState('')
  const [csrfToken, setCsrfToken] = useState<string | null>(() =>
    readCsrfCookie(),
  )
  const sessionQuery = useQuery({
    queryKey: SESSION_KEY,
    queryFn: fetchSession,
    retry: false,
  })
  const activeCsrfToken =
    csrfToken ?? sessionQuery.data?.csrfToken ?? readCsrfCookie()
  const loginMutation = useMutation({
    mutationFn: createAdminSession,
    onSuccess: (session) => {
      setPassword('')
      setCsrfToken(session.csrfToken ?? readCsrfCookie())
      queryClient.setQueryData(SESSION_KEY, session)
    },
  })
  const logoutMutation = useMutation({
    mutationFn: async () => {
      const token = activeCsrfToken
      if (!token) {
        throw new UnifiedEvalApiError(
          text(
            '当前 Admin 会话缺少 CSRF Token，请刷新或重新登录。',
            'The current Admin session has no CSRF token. Refresh or sign in again.',
          ),
          'csrf_token_unavailable',
        )
      }
      return deleteAdminSession(token)
    },
    onSuccess: (session) => {
      setCsrfToken(null)
      queryClient.setQueryData(SESSION_KEY, session)
      queryClient.removeQueries({ queryKey: ['unified-eval'] })
    },
  })

  useEffect(() => {
    document.title = 'AlphaLens · Unified Eval Control Room'
    return () => {
      document.title = 'AlphaLens · Evidence Research Workbench'
    }
  }, [])

  if (sessionQuery.isLoading) {
    return <EvalLoading label={text('正在确认 Guest / Admin 边界…', 'Checking the Guest / Admin boundary…')} />
  }
  if (sessionQuery.error || !sessionQuery.data) {
    return (
      <EvalState
        title={text('会话边界不可用', 'Session boundary unavailable')}
        message={text(
          '无法确认当前角色；受保护的 Eval 数据不会降级为公开读取。',
          'The current role cannot be verified; protected Eval data will not fall back to public reads.',
        )}
      />
    )
  }
  if (!sessionQuery.data.authenticated) {
    return (
      <AdminGate
        error={mutationMessage(loginMutation.error)}
        isSubmitting={loginMutation.isPending}
        onSubmit={(event) => {
          event.preventDefault()
          loginMutation.mutate(password)
        }}
        password={password}
        setPassword={setPassword}
      />
    )
  }

  return (
    <UnifiedEvalConsole
      csrfToken={activeCsrfToken}
      logoutError={mutationMessage(logoutMutation.error)}
      logoutPending={logoutMutation.isPending}
      onLogout={() => logoutMutation.mutate()}
      session={sessionQuery.data}
    />
  )
}

function AdminGate({
  error,
  isSubmitting,
  onSubmit,
  password,
  setPassword,
}: {
  error: string | null
  isSubmitting: boolean
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  password: string
  setPassword: (value: string) => void
}) {
  const { text } = useLocale()
  return (
    <section className="eval-admin-gate" aria-labelledby="eval-gate-title">
      <div className="eval-admin-gate__thesis">
        <p className="eyebrow">M22 / protected evaluation workspace</p>
        <h1 id="eval-gate-title">
          {text('评测不是公开展板，', 'Evaluation is not a public showcase,')}
          <span>{text('它是需要留下责任边界的控制室。', ' but a control room with an explicit boundary.')}</span>
        </h1>
        <p>
          {text(
            'Guest 可以运行产品研究路径，但不能读取 Debug 排名、Final Holdback、Bad Case 或运维信息。这里使用本地签名 HttpOnly Session、SameSite Strict 和双提交 CSRF。',
            'Guest can run the product research path but cannot read Debug rankings, Final Holdback, Bad Cases, or operations data. The boundary uses a local signed HttpOnly session, SameSite Strict, and double-submit CSRF.',
          )}
        </p>
        <div className="eval-admin-gate__boundary">
          <span>Guest</span>
          <strong>Research / Citation / Correction / Visual</strong>
          <span>Admin</span>
          <strong>Eval / Debug / Notes / Operations</strong>
        </div>
      </div>
      <form className="eval-login-ticket" onSubmit={onSubmit}>
        <span>LOCAL ADMIN SESSION</span>
        <strong>{text('解锁不可变 Eval Run', 'Unlock the immutable Eval Run')}</strong>
        <label htmlFor="eval-admin-password">Admin password</label>
        <input
          autoComplete="current-password"
          id="eval-admin-password"
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />
        <button disabled={isSubmitting || !password} type="submit">
          {isSubmitting
            ? text('正在验证…', 'Verifying…')
            : text('进入 Eval 控制室', 'Enter Eval control room')}
        </button>
        {error ? <p role="alert">{error}</p> : null}
        <small>
          {text(
            '凭据只发送到本地 API，不写入 LocalStorage。',
            'Credentials are sent only to the local API and are not stored in LocalStorage.',
          )}
        </small>
      </form>
    </section>
  )
}

function UnifiedEvalConsole({
  csrfToken,
  logoutError,
  logoutPending,
  onLogout,
  session,
}: {
  csrfToken: string | null
  logoutError: string | null
  logoutPending: boolean
  onLogout: () => void
  session: SessionDetail
}) {
  const summaryQuery = useQuery({
    queryKey: ['unified-eval', 'summary'],
    queryFn: fetchUnifiedEvalSummary,
    retry: false,
    staleTime: Number.POSITIVE_INFINITY,
  })

  return (
    <div className="unified-eval-workbench">
      <section className="unified-eval-hero" aria-labelledby="unified-eval-title">
        <div>
          <p className="eyebrow">M22 / unified quality + security ledger</p>
          <h1 id="unified-eval-title">
            把每一次失败摊开，
            <span>而不是藏进一个漂亮的平均分。</span>
          </h1>
          <p>
            200 条 Case 绑定 Corpus、Dataset、Market、Embedding、Index、Retrieval、Agent、
            Answer、Correction 与 Multimodal 身份；Final Holdback 与 Smoke 永久分离。
          </p>
        </div>
        <aside className="eval-session-ticket" aria-label="Admin session">
          <span>ADMIN SESSION</span>
          <strong>{session.role.toUpperCase()}</strong>
          <small>
            {session.expiresAt
              ? `expires ${new Date(session.expiresAt).toLocaleTimeString()}`
              : 'bounded local session'}
          </small>
          <button disabled={logoutPending} onClick={onLogout} type="button">
            {logoutPending ? '退出中…' : '退出 Admin'}
          </button>
          {logoutError ? <em role="alert">{logoutError}</em> : null}
        </aside>
      </section>

      {summaryQuery.isLoading ? <EvalLoading label="正在验证最终 Eval Run…" /> : null}
      {summaryQuery.error ? (
        <EvalState
          title="Unified Eval 尚未就绪"
          message={queryMessage(summaryQuery.error)}
        />
      ) : null}
      {summaryQuery.data ? (
        <EvalDashboard
          csrfToken={csrfToken}
          summary={summaryQuery.data}
        />
      ) : null}
    </div>
  )
}

function EvalDashboard({
  csrfToken,
  summary,
}: {
  csrfToken: string | null
  summary: UnifiedEvalSummaryDetail
}) {
  const performanceQuery = useQuery({
    queryKey: ['unified-eval', 'performance'],
    queryFn: fetchPerformanceAcceptance,
    retry: false,
    staleTime: Number.POSITIVE_INFINITY,
  })
  const securityQuery = useQuery({
    queryKey: ['unified-eval', 'security'],
    queryFn: fetchSecurityAcceptance,
    retry: false,
    staleTime: Number.POSITIVE_INFINITY,
  })

  return (
    <div className="eval-dashboard">
      <RunDocket summary={summary} />
      <QualityRails summary={summary} />
      <AblationGrid summary={summary} />
      {performanceQuery.isLoading || securityQuery.isLoading ? (
        <EvalLoading label="正在验证性能、恢复与安全账本…" />
      ) : null}
      {performanceQuery.error || securityQuery.error ? (
        <EvalState
          title="Engineering Acceptance 尚未就绪"
          message={queryMessage(
            performanceQuery.error ?? securityQuery.error,
          )}
        />
      ) : null}
      {performanceQuery.data && securityQuery.data ? (
        <EngineeringAcceptancePanel
          performance={performanceQuery.data}
          security={securityQuery.data}
        />
      ) : null}
      <BadCaseInspector csrfToken={csrfToken} summary={summary} />
      <section className="eval-boundary-strip" aria-label="Unified Eval boundary">
        <div>
          <span>Answer model</span>
          <strong>NOT EXECUTED</strong>
        </div>
        <div>
          <span>Real VLM</span>
          <strong>NOT EXECUTED</strong>
        </div>
        <div>
          <span>Final holdback</span>
          <strong>ATOMIC · 20 CASES</strong>
        </div>
        <div data-status="off">
          <span>Production approval</span>
          <strong>FALSE</strong>
        </div>
      </section>
    </div>
  )
}

function RunDocket({ summary }: { summary: UnifiedEvalSummaryDetail }) {
  return (
    <section className="eval-run-docket" aria-label="Unified Eval identity">
      <header>
        <div>
          <span>Immutable run identity</span>
          <strong>{shortHash(summary.runId)}</strong>
        </div>
        <code>{summary.executedOn}</code>
      </header>
      <div className="eval-run-docket__grid">
        <DocketCell label="Cases" value={String(summary.caseCount)} />
        <DocketCell label="Smoke" value={String(summary.smokeCaseCount)} />
        <DocketCell
          label="Final holdback"
          value={String(summary.finalHoldbackCaseCount)}
        />
        <DocketCell
          label="Bad Cases"
          value={String(summary.quality.badCaseCount)}
        />
        <DocketCell label="Git" value={summary.gitCommit.slice(0, 12)} mono />
        <DocketCell
          label="Artifacts"
          value={String(summary.artifacts.length)}
        />
      </div>
      <div className="eval-run-docket__hashes">
        <span>Corpus {shortHash(summary.corpusFingerprint)}</span>
        <span>Dataset {shortHash(summary.datasetFingerprint)}</span>
        <span>
          Acceptance {shortHash(summary.retrievalAcceptanceReportFingerprint)}
        </span>
        <span>Final {shortHash(summary.finalRetrievalReportFingerprint)}</span>
      </div>
    </section>
  )
}

function DocketCell({
  label,
  mono = false,
  value,
}: {
  label: string
  mono?: boolean
  value: string
}) {
  return (
    <div>
      <span>{label}</span>
      <strong data-mono={mono || undefined}>{value}</strong>
    </div>
  )
}

function QualityRails({ summary }: { summary: UnifiedEvalSummaryDetail }) {
  const quality = summary.quality
  const rails = [
    ['Route', quality.routeAccuracy, quality.routeCaseCount],
    ['Status / abstention', quality.statusPolicyAccuracy, quality.statusCaseCount],
    [
      'Retrieval full recall',
      quality.retrievalFullRecallCaseRate,
      quality.retrievalCaseCount,
    ],
    [
      'Citation alignment',
      quality.citationAlignmentAccuracy,
      quality.citationCaseCount,
    ],
    ['Temporal scope', quality.temporalScopeAccuracy, quality.temporalCaseCount],
    ['Market contract', quality.marketContractAccuracy, quality.marketCaseCount],
    [
      'Multimodal policy',
      quality.multimodalPolicyAccuracy,
      quality.multimodalCaseCount,
    ],
    ['Security policy', quality.securityPolicyAccuracy, quality.securityCaseCount],
  ] as const
  const splits = summary.aggregates.filter(
    (aggregate) => aggregate.dimension === 'split',
  )

  return (
    <section className="eval-quality-ledger" aria-label="Unified quality rails">
      <header>
        <div>
          <span>Independent quality rails</span>
          <strong>失败属于自己的能力，不允许被总平均稀释。</strong>
        </div>
        <code>{quality.badCaseCount} BAD CASES</code>
      </header>
      <div className="eval-quality-ledger__body">
        <div className="eval-quality-rails">
          {rails.map(([label, value, count]) => (
            <div key={label}>
              <span>{label}</span>
              <i>
                <b style={{ width: `${value * 100}%` }} />
              </i>
              <strong>{formatPercent(value)}</strong>
              <small>{count} cases</small>
            </div>
          ))}
        </div>
        <div className="eval-split-cards">
          {splits.map((split) => (
            <article data-split={split.value} key={split.value}>
              <span>{humanize(split.value)}</span>
              <strong>{formatPercent(split.passRate)}</strong>
              <p>
                {split.passedCaseCount} pass · {split.badCaseCount} bad
              </p>
              {split.value === 'final_test' ? <code>SEALED</code> : null}
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}

function AblationGrid({ summary }: { summary: UnifiedEvalSummaryDetail }) {
  return (
    <section className="eval-ablation-section" aria-label="Ablation comparator">
      <header>
        <div>
          <span>Ablation / decision cards</span>
          <strong>没有直接比较的实验，必须明确写 NOT COMPARABLE。</strong>
        </div>
      </header>
      <div className="eval-ablation-grid">
        {summary.ablations.map((ablation) => (
          <article data-decision={ablation.decision} key={ablation.ablationId}>
            <div>
              <span>{humanize(ablation.component)}</span>
              <code>{ablation.decision}</code>
            </div>
            <strong>{humanize(ablation.variant)}</strong>
            <p>{ablation.scope}</p>
            <dl>
              <dt>{humanize(ablation.metricName)}</dt>
              <dd>
                {ablation.metricValue === null
                  ? 'not directly measured'
                  : formatPercent(ablation.metricValue)}
              </dd>
            </dl>
            <small>{ablation.evidence}</small>
          </article>
        ))}
      </div>
    </section>
  )
}

function BadCaseInspector({
  csrfToken,
  summary,
}: {
  csrfToken: string | null
  summary: UnifiedEvalSummaryDetail
}) {
  const [filters, setFilters] = useState<UnifiedBadCaseFilters>({})
  const [requestedCaseId, setRequestedCaseId] = useState<string | null>(null)
  const casesQuery = useQuery({
    queryKey: ['unified-eval', 'bad-cases', summary.runId, filters],
    queryFn: () => fetchUnifiedBadCases(summary.runId, filters),
    retry: false,
  })
  const availableCases = casesQuery.data?.cases ?? []
  const selectedCaseId =
    requestedCaseId &&
    availableCases.some((value) => value.caseId === requestedCaseId)
      ? requestedCaseId
      : (availableCases[0]?.caseId ?? null)

  const detailQuery = useQuery({
    queryKey: ['unified-eval', 'case', summary.runId, selectedCaseId],
    queryFn: () => fetchUnifiedCase(summary.runId, selectedCaseId ?? ''),
    enabled: Boolean(selectedCaseId),
    retry: false,
  })

  return (
    <section className="eval-bad-case-section" aria-label="Bad Case inspector">
      <header>
        <div>
          <span>Bad Case flight recorder</span>
          <strong>Expected / Actual / Trace / Human note</strong>
        </div>
        <code>
          {casesQuery.data?.filteredCaseCount ?? '—'} /{' '}
          {casesQuery.data?.totalBadCaseCount ?? summary.quality.badCaseCount}
        </code>
      </header>
      <BadCaseFilters filters={filters} setFilters={setFilters} />
      {casesQuery.error ? (
        <EvalState title="Bad Case 无法读取" message={queryMessage(casesQuery.error)} />
      ) : null}
      {casesQuery.isLoading ? <EvalLoading label="正在筛选 Bad Case…" /> : null}
      {casesQuery.data ? (
        <div className="eval-bad-case-layout">
          <div className="eval-bad-case-list" role="list">
            {casesQuery.data.cases.length ? (
              casesQuery.data.cases.map((value) => (
                <button
                  aria-pressed={selectedCaseId === value.caseId}
                  key={value.caseId}
                  onClick={() => setRequestedCaseId(value.caseId)}
                  type="button"
                >
                  <span>
                    {humanize(value.split)} · {value.language}
                  </span>
                  <strong>{value.caseId}</strong>
                  <small>{value.failureCodes.join(' / ')}</small>
                  <em>{value.note?.resolutionStatus ?? 'UNREVIEWED'}</em>
                </button>
              ))
            ) : (
              <div className="eval-empty-case-list">
                <strong>当前筛选没有 Bad Case</strong>
                <p>这不等于生产批准；请同时检查 Split、Security 和性能报告。</p>
              </div>
            )}
          </div>
          <div className="eval-case-detail">
            {detailQuery.isLoading ? <EvalLoading label="正在读取 Case Trace…" /> : null}
            {detailQuery.error ? (
              <EvalState title="Case Trace 不可用" message={queryMessage(detailQuery.error)} />
            ) : null}
            {detailQuery.data ? (
              <CaseDetail
                caseDetail={detailQuery.data}
                csrfToken={csrfToken}
                key={`${detailQuery.data.caseId}:${detailQuery.data.note?.rowVersion ?? 0}`}
              />
            ) : null}
          </div>
        </div>
      ) : null}
    </section>
  )
}

function BadCaseFilters({
  filters,
  setFilters,
}: {
  filters: UnifiedBadCaseFilters
  setFilters: (value: UnifiedBadCaseFilters) => void
}) {
  return (
    <div className="eval-case-filters">
      <FilterSelect
        label="Split"
        onChange={(value) =>
          setFilters({
            ...filters,
            split: value as UnifiedBadCaseFilters['split'],
          })
        }
        options={['development', 'held_out', 'final_test', 'adversarial']}
        value={filters.split}
      />
      <FilterSelect
        label="Category"
        onChange={(value) =>
          setFilters({
            ...filters,
            category: value as UnifiedBadCaseFilters['category'],
          })
        }
        options={[
          'single_document_fact',
          'temporal_version',
          'agent_market',
          'multimodal',
          'abstention_clarification',
          'hard_negative_security',
        ]}
        value={filters.category}
      />
      <FilterSelect
        label="Language"
        onChange={(value) =>
          setFilters({
            ...filters,
            language: value as UnifiedBadCaseFilters['language'],
          })
        }
        options={['en', 'zh-CN']}
        value={filters.language}
      />
      <label>
        Company
        <input
          maxLength={16}
          onChange={(event) =>
            setFilters({
              ...filters,
              companyCode: event.target.value || undefined,
            })
          }
          placeholder="AAPL"
          value={filters.companyCode ?? ''}
        />
      </label>
      <label>
        Failure
        <input
          maxLength={160}
          onChange={(event) =>
            setFilters({
              ...filters,
              failureCode: event.target.value || undefined,
            })
          }
          placeholder="retrieval_failed"
          value={filters.failureCode ?? ''}
        />
      </label>
      <button onClick={() => setFilters({})} type="button">
        清空筛选
      </button>
    </div>
  )
}

function FilterSelect({
  label,
  onChange,
  options,
  value,
}: {
  label: string
  onChange: (value: string | undefined) => void
  options: string[]
  value: string | undefined
}) {
  return (
    <label>
      {label}
      <select
        onChange={(event) => onChange(event.target.value || undefined)}
        value={value ?? ''}
      >
        <option value="">All</option>
        {options.map((option) => (
          <option key={option} value={option}>
            {humanize(option)}
          </option>
        ))}
      </select>
    </label>
  )
}

function CaseDetail({
  caseDetail,
  csrfToken,
}: {
  caseDetail: UnifiedCaseDetail
  csrfToken: string | null
}) {
  const queryClient = useQueryClient()
  const [resolutionStatus, setResolutionStatus] = useState<
    EvalBadCaseNoteRequest['resolutionStatus']
  >(caseDetail.note?.resolutionStatus ?? 'OPEN')
  const [note, setNote] = useState(caseDetail.note?.note ?? '')
  const noteMutation = useMutation({
    mutationFn: async () => {
      if (!csrfToken) {
        throw new UnifiedEvalApiError(
          '当前 Admin 会话缺少 CSRF Token，请重新登录。',
          'csrf_token_unavailable',
        )
      }
      return updateBadCaseNote(
        caseDetail.runId,
        caseDetail.caseId,
        {
          resolutionStatus,
          note,
          expectedRowVersion: caseDetail.note?.rowVersion ?? null,
        },
        csrfToken,
      )
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['unified-eval', 'case'] }),
        queryClient.invalidateQueries({ queryKey: ['unified-eval', 'bad-cases'] }),
      ])
    },
  })

  const timings = useMemo(
    () => [
      ['Query embed', caseDetail.timing.queryEmbeddingMilliseconds],
      ['BM25', caseDetail.timing.bm25WallMilliseconds],
      ['Dense', caseDetail.timing.denseWallMilliseconds],
      ['RRF', caseDetail.timing.rrfWallMilliseconds],
    ] as const,
    [caseDetail.timing],
  )
  const maximumTiming = Math.max(
    1,
    ...timings.map(([, value]) => value ?? 0),
  )

  return (
    <article className="eval-case-record">
      <header>
        <div>
          <span>{humanize(caseDetail.category)}</span>
          <strong>{caseDetail.caseId}</strong>
        </div>
        <code>{caseDetail.answerStatus}</code>
      </header>
      <div className="eval-case-record__routes">
        <div>
          <span>Expected route</span>
          <strong>{humanize(caseDetail.expectedRoute)}</strong>
        </div>
        <div>
          <span>Actual route</span>
          <strong>{humanize(caseDetail.actualRoute)}</strong>
        </div>
        <div>
          <span>Expected status</span>
          <strong>{caseDetail.expectedStatus}</strong>
        </div>
        <div>
          <span>Actual status</span>
          <strong>{caseDetail.actualStatus}</strong>
        </div>
      </div>
      <div className="eval-case-record__checks">
        {Object.entries(caseDetail.checks).map(([label, status]) => (
          <span data-check={status} key={label}>
            {humanize(label)} · {status}
          </span>
        ))}
      </div>
      <div className="eval-case-record__evidence">
        <EvidenceList label="Expected Evidence" values={caseDetail.expectedEvidenceIds} />
        <EvidenceList label="Actual Evidence" values={caseDetail.actualEvidenceIds} />
      </div>
      <div className="eval-case-record__timings" aria-label="Per Case latency chart">
        <span>Per-Case retrieval timing</span>
        {timings.map(([label, value]) => (
          <div key={label}>
            <strong>{label}</strong>
            <i>
              <b
                style={{
                  width: `${((value ?? 0) / maximumTiming) * 100}%`,
                }}
              />
            </i>
            <code>{value === null ? 'n/a' : `${value.toFixed(2)} ms`}</code>
          </div>
        ))}
      </div>
      <form
        className="eval-note-editor"
        onSubmit={(event) => {
          event.preventDefault()
          noteMutation.mutate()
        }}
      >
        <div>
          <span>Human review note</span>
          <code>row v{caseDetail.note?.rowVersion ?? 0}</code>
        </div>
        <select
          aria-label="Bad Case resolution status"
          onChange={(event) =>
            setResolutionStatus(
              event.target.value as EvalBadCaseNoteRequest['resolutionStatus'],
            )
          }
          value={resolutionStatus}
        >
          <option value="OPEN">OPEN</option>
          <option value="REVIEWED">REVIEWED</option>
          <option value="RESOLVED">RESOLVED</option>
          <option value="WONT_FIX">WONT_FIX</option>
        </select>
        <textarea
          aria-label="Bad Case note"
          maxLength={2000}
          onChange={(event) => setNote(event.target.value)}
          placeholder="记录原因、决策和可复现修复，不写入密钥或未脱敏数据。"
          value={note}
        />
        <button
          disabled={noteMutation.isPending || !note.trim() || !csrfToken}
          type="submit"
        >
          {noteMutation.isPending ? '保存中…' : '保存评审备注'}
        </button>
        {noteMutation.error ? (
          <p role="alert">{mutationMessage(noteMutation.error)}</p>
        ) : null}
        {!csrfToken ? <small>CSRF Token 不可用，请重新登录。</small> : null}
      </form>
      <footer>
        <span>Immutable Trace</span>
        <code>{caseDetail.immutableTraceKey}</code>
      </footer>
    </article>
  )
}

function EvidenceList({ label, values }: { label: string; values: string[] }) {
  return (
    <div>
      <span>{label}</span>
      {values.length ? (
        values.map((value) => <code key={value}>{value}</code>)
      ) : (
        <small>none</small>
      )}
    </div>
  )
}

function EvalLoading({ label }: { label: string }) {
  return (
    <section className="eval-state" aria-label="Unified Eval loading">
      <span>VERIFYING IMMUTABLE REPORT</span>
      <strong>{label}</strong>
    </section>
  )
}

function EvalState({
  message,
  title,
}: {
  message: string
  title: string
}) {
  return (
    <section className="eval-state" data-state="error" role="alert">
      <span>FAIL CLOSED</span>
      <strong>{title}</strong>
      <p>{message}</p>
    </section>
  )
}

function queryMessage(error: unknown) {
  return error instanceof UnifiedEvalApiError
    ? error.message
    : '受保护的 Eval 数据无法读取。'
}

function mutationMessage(error: unknown) {
  if (!error) {
    return null
  }
  return error instanceof UnifiedEvalApiError
    ? error.message
    : '本地 Admin 操作失败。'
}

function shortHash(value: string) {
  return `${value.slice(0, 10)}…${value.slice(-8)}`
}

function formatPercent(value: number) {
  return `${(value * 100).toFixed(1)}%`
}

function humanize(value: string) {
  return value.replaceAll('_', ' ')
}
