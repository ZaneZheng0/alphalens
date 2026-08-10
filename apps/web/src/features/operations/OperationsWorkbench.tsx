import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useEffect, useMemo, useState } from 'react'

import {
  createAdminSession,
  deleteAdminSession,
  fetchSession,
  readCsrfCookie,
  type SessionDetail,
} from '../unified-eval/unifiedEvalApi'
import {
  createDocumentOperation,
  type DocumentInventoryDetail,
  type DocumentInventoryFilters,
  type DocumentInventoryItem,
  type DocumentOperationDetail,
  type DocumentOperationRequest,
  fetchDocumentInventory,
  fetchDocumentInventoryDetail,
  fetchDocumentOperationHistory,
  fetchOperationsBoundary,
  OperationsApiError,
} from './operationsApi'
import { useLocale } from '../../app/localeContext'

const SESSION_KEY = ['local-session'] as const
const STAGES = [
  'uploaded',
  'parsing',
  'cleaning',
  'chunking',
  'embedding',
  'indexed',
  'failed',
] as const

export function OperationsWorkbench() {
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
      if (!activeCsrfToken) {
        throw new OperationsApiError(
          text(
            '当前 Admin 会话缺少 CSRF Token，请重新登录。',
            'The current Admin session has no CSRF token. Sign in again.',
          ),
          'csrf_token_unavailable',
        )
      }
      return deleteAdminSession(activeCsrfToken)
    },
    onSuccess: (session) => {
      setCsrfToken(null)
      queryClient.setQueryData(SESSION_KEY, session)
      queryClient.removeQueries({ queryKey: ['document-operations'] })
    },
  })

  useEffect(() => {
    document.title = 'AlphaLens · Document Operations Console'
    return () => {
      document.title = 'AlphaLens · Evidence Research Workbench'
    }
  }, [])

  if (sessionQuery.isLoading) {
    return <OperationsState title={text('正在确认运维访问边界…', 'Checking the operations boundary…')} />
  }
  if (sessionQuery.error || !sessionQuery.data) {
    return (
      <OperationsState
        title={text('会话边界不可用', 'Session boundary unavailable')}
        message={text(
          '文档清单、失败历史和操作入口不会降级为公开读取。',
          'Document inventory, failure history, and operation controls will not fall back to public reads.',
        )}
      />
    )
  }
  if (!sessionQuery.data.authenticated) {
    return (
      <OperationsAdminGate
        error={errorMessage(loginMutation.error)}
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
    <OperationsConsole
      csrfToken={activeCsrfToken}
      logoutError={errorMessage(logoutMutation.error)}
      logoutPending={logoutMutation.isPending}
      onLogout={() => logoutMutation.mutate()}
      session={sessionQuery.data}
    />
  )
}

function OperationsAdminGate({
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
    <section className="operations-gate" aria-labelledby="operations-gate-title">
      <div className="operations-gate__manifest">
        <p className="eyebrow">M23 / immutable corpus operations</p>
        <h1 id="operations-gate-title">
          {text('运维不是删除按钮，', 'Operations is not a delete button,')}
          <span>{text('而是一张可以追责的制品清单。', ' but an accountable artifact ledger.')}</span>
        </h1>
        <p>
          {text(
            '这里展示 123 份冻结 Filing 的 Source、Viewer、DocumentIR、Chunk、Embedding 与 Index 身份。浏览器只能创建固定操作记录，不能执行任意命令或删除最终语料。',
            'This console shows Source, Viewer, DocumentIR, Chunk, Embedding, and Index identities for 123 frozen filings. The browser creates typed operation records only; it cannot run arbitrary commands or delete the final corpus.',
          )}
        </p>
        <div className="operations-gate__stamp">
          <span>Web</span>
          <strong>Typed plan + CSRF</strong>
          <span>CLI</span>
          <strong>Fixed Python executor</strong>
          <span>Source</span>
          <strong>Immutable / delete denied</strong>
        </div>
      </div>
      <form className="operations-ticket" onSubmit={onSubmit}>
        <span>LOCAL ADMIN SESSION</span>
        <strong>{text('打开 Document Operations', 'Open Document Operations')}</strong>
        <label htmlFor="operations-admin-password">Admin password</label>
        <input
          autoComplete="current-password"
          id="operations-admin-password"
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />
        <button disabled={isSubmitting || !password} type="submit">
          {isSubmitting
            ? text('正在验证…', 'Verifying…')
            : text('进入运维台', 'Enter operations console')}
        </button>
        {error ? <p role="alert">{error}</p> : null}
        <small>
          {text(
            '凭据只发送到本地 API，不写入浏览器持久存储。',
            'Credentials are sent only to the local API and are not stored in browser persistence.',
          )}
        </small>
      </form>
    </section>
  )
}

function OperationsConsole({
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
  const queryClient = useQueryClient()
  const [filters, setFilters] = useState<DocumentInventoryFilters>({})
  const [selectedDocumentId, setSelectedDocumentId] = useState<string | null>(
    null,
  )
  const [lastOperation, setLastOperation] =
    useState<DocumentOperationDetail | null>(null)
  const boundaryQuery = useQuery({
    queryKey: ['document-operations', 'boundary'],
    queryFn: fetchOperationsBoundary,
    retry: false,
  })
  const inventoryQuery = useQuery({
    queryKey: ['document-operations', 'inventory', filters],
    queryFn: () => fetchDocumentInventory(filters),
    retry: false,
  })
  const effectiveDocumentId =
    selectedDocumentId ?? inventoryQuery.data?.documents[0]?.documentId ?? null
  const detailQuery = useQuery({
    queryKey: ['document-operations', 'detail', effectiveDocumentId],
    queryFn: () => fetchDocumentInventoryDetail(effectiveDocumentId ?? ''),
    enabled: effectiveDocumentId !== null,
    retry: false,
  })
  const historyQuery = useQuery({
    queryKey: ['document-operations', 'history', effectiveDocumentId],
    queryFn: () =>
      fetchDocumentOperationHistory(effectiveDocumentId ?? undefined),
    enabled: effectiveDocumentId !== null,
    retry: false,
  })
  const operationMutation = useMutation({
    mutationFn: async (action: DocumentOperationRequest['action']) => {
      if (!effectiveDocumentId || !csrfToken) {
        throw new OperationsApiError(
          '当前操作缺少文档或 CSRF 身份。',
          'document_operation_context_missing',
        )
      }
      return createDocumentOperation(
        effectiveDocumentId,
        { action },
        csrfToken,
        createIdempotencyKey(effectiveDocumentId, action),
      )
    },
    onSuccess: (operation) => {
      setLastOperation(operation)
      void queryClient.invalidateQueries({
        queryKey: ['document-operations'],
      })
    },
  })

  const companies = useMemo(
    () =>
      Array.from(
        new Set(
          inventoryQuery.data?.documents.map((value) => value.companyCode) ?? [],
        ),
      ).sort(),
    [inventoryQuery.data?.documents],
  )

  return (
    <section className="operations-console" aria-label="Document operations console">
      <header className="operations-console__masthead">
        <div>
          <p className="eyebrow">M23 / final corpus ledger</p>
          <h1>
            让每一份 Filing
            <span>沿着同一条制品轨道接受检查。</span>
          </h1>
          <p>
            文档列表不是另一份可漂移的数据库。页面直接投影冻结 Corpus、派生 Artifact
            和 PostgreSQL 操作历史，并把重建动作限制在固定 Python Executor。
          </p>
        </div>
        <div className="operations-session-card">
          <span>{session.role.toUpperCase()} SESSION</span>
          <strong>Operations access · {session.operationsAccess ? 'ON' : 'OFF'}</strong>
          <code>{session.expiresAt ?? 'local session'}</code>
          <button disabled={logoutPending} onClick={onLogout} type="button">
            {logoutPending ? '正在退出…' : '退出 Admin'}
          </button>
          {logoutError ? <p role="alert">{logoutError}</p> : null}
        </div>
      </header>

      <div className="operations-boundary-strip">
        <BoundaryCell label="Inventory" value="123 immutable documents" />
        <BoundaryCell label="Automatic" value="verify only" />
        <BoundaryCell label="Rebuild" value="explicit CLI" />
        <BoundaryCell label="Delete" value="blocked + audited" />
        <BoundaryCell
          label="Arbitrary execution"
          value={
            boundaryQuery.data?.arbitraryExecutionEnabled === false
              ? 'disabled'
              : 'checking'
          }
        />
      </div>

      <InventoryFilters
        companies={companies}
        filters={filters}
        onChange={setFilters}
      />

      {inventoryQuery.isLoading ? (
        <OperationsState title="正在读取最终语料清单…" />
      ) : inventoryQuery.error || !inventoryQuery.data ? (
        <OperationsState
          title="文档清单不可用"
          message={errorMessage(inventoryQuery.error) ?? '最终语料无法验证。'}
        />
      ) : (
        <div className="operations-grid">
          <DocumentInventoryTable
            documents={inventoryQuery.data.documents}
            onSelect={setSelectedDocumentId}
            selectedDocumentId={effectiveDocumentId}
            total={inventoryQuery.data.filteredDocumentCount}
          />
          <DocumentOperationsInspector
            detail={detailQuery.data}
            detailError={errorMessage(detailQuery.error)}
            history={historyQuery.data?.operations ?? []}
            isLoading={detailQuery.isLoading}
            lastOperation={lastOperation}
            mutationError={errorMessage(operationMutation.error)}
            mutationPending={operationMutation.isPending}
            onAction={(action) => operationMutation.mutate(action)}
          />
        </div>
      )}
    </section>
  )
}

function InventoryFilters({
  companies,
  filters,
  onChange,
}: {
  companies: string[]
  filters: DocumentInventoryFilters
  onChange: (value: DocumentInventoryFilters) => void
}) {
  return (
    <div className="operations-filters" aria-label="Document inventory filters">
      <label className="operations-filters__search">
        <span>Search immutable inventory</span>
        <input
          onChange={(event) =>
            onChange({ ...filters, search: event.target.value || undefined })
          }
          placeholder="Document ID, title, company, report period"
          type="search"
          value={filters.search ?? ''}
        />
      </label>
      <FilterSelect
        label="Company"
        onChange={(value) =>
          onChange({ ...filters, companyCode: value || undefined })
        }
        value={filters.companyCode ?? ''}
      >
        <option value="">All companies</option>
        {companies.map((company) => (
          <option key={company} value={company}>
            {company}
          </option>
        ))}
      </FilterSelect>
      <FilterSelect
        label="Split"
        onChange={(value) =>
          onChange({
            ...filters,
            split: (value || undefined) as DocumentInventoryFilters['split'],
          })
        }
        value={filters.split ?? ''}
      >
        <option value="">All splits</option>
        <option value="development">Development</option>
        <option value="held_out">Held-out</option>
        <option value="final_test">Final holdback</option>
        <option value="adversarial">Adversarial</option>
      </FilterSelect>
      <FilterSelect
        label="Pipeline"
        onChange={(value) =>
          onChange({
            ...filters,
            ingestionStatus: (
              value || undefined
            ) as DocumentInventoryFilters['ingestionStatus'],
          })
        }
        value={filters.ingestionStatus ?? ''}
      >
        <option value="">All stages</option>
        {STAGES.map((stage) => (
          <option key={stage} value={stage}>
            {stage}
          </option>
        ))}
      </FilterSelect>
      <button onClick={() => onChange({})} type="button">
        Reset filters
      </button>
    </div>
  )
}

function FilterSelect({
  children,
  label,
  onChange,
  value,
}: {
  children: React.ReactNode
  label: string
  onChange: (value: string) => void
  value: string
}) {
  return (
    <label>
      <span>{label}</span>
      <select onChange={(event) => onChange(event.target.value)} value={value}>
        {children}
      </select>
    </label>
  )
}

function DocumentInventoryTable({
  documents,
  onSelect,
  selectedDocumentId,
  total,
}: {
  documents: DocumentInventoryItem[]
  onSelect: (documentId: string) => void
  selectedDocumentId: string | null
  total: number
}) {
  return (
    <section className="document-inventory" aria-label="Final corpus document inventory">
      <header>
        <div>
          <span>IMMUTABLE DOCUMENT REGISTER</span>
          <strong>{total} matching records</strong>
        </div>
        <code>source → IR → chunk → vector → index</code>
      </header>
      {documents.length === 0 ? (
        <p className="operations-empty">当前筛选没有文档。重置筛选以恢复完整清单。</p>
      ) : (
        <div className="document-inventory__scroll">
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Company</th>
                <th>Published</th>
                <th>Version</th>
                <th>Parse</th>
                <th>Chunks</th>
                <th>Pipeline</th>
              </tr>
            </thead>
            <tbody>
              {documents.map((document) => (
                <tr
                  aria-selected={document.documentId === selectedDocumentId}
                  key={document.documentId}
                  onClick={() => onSelect(document.documentId)}
                >
                  <td>
                    <button onClick={() => onSelect(document.documentId)} type="button">
                      <strong>{document.title}</strong>
                      <code>{document.documentId}</code>
                    </button>
                  </td>
                  <td>
                    <strong>{document.companyCode}</strong>
                    <span>{document.industry}</span>
                  </td>
                  <td>
                    <strong>{document.filingDate}</strong>
                    <span>{document.reportPeriod}</span>
                  </td>
                  <td>
                    <strong>{document.documentType}</strong>
                    <span>{splitLabel(document.split)}</span>
                  </td>
                  <td>
                    <strong>{formatPercent(document.parseQuality)}</strong>
                    <span>{document.parseStatus}</span>
                  </td>
                  <td>
                    <strong>{document.childCount.toLocaleString()}</strong>
                    <span>{document.parentCount.toLocaleString()} parents</span>
                  </td>
                  <td>
                    <StatusPill status={document.ingestionStatus} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function DocumentOperationsInspector({
  detail,
  detailError,
  history,
  isLoading,
  lastOperation,
  mutationError,
  mutationPending,
  onAction,
}: {
  detail: DocumentInventoryDetail | undefined
  detailError: string | null
  history: DocumentOperationDetail[]
  isLoading: boolean
  lastOperation: DocumentOperationDetail | null
  mutationError: string | null
  mutationPending: boolean
  onAction: (action: DocumentOperationRequest['action']) => void
}) {
  if (isLoading) {
    return <OperationsState title="正在核验所选文档…" compact />
  }
  if (!detail) {
    return (
      <OperationsState
        compact
        message={detailError ?? '选择一份文档查看 Pipeline。'}
        title="Document inspector 尚未就绪"
      />
    )
  }
  return (
    <aside className="document-operations-inspector" aria-label="Document pipeline inspector">
      <header>
        <span>{detail.companyCode} · {detail.documentType}</span>
        <strong>{detail.title}</strong>
        <code>{detail.documentId}</code>
      </header>

      <PipelineRail current={detail.ingestionStatus} />

      <div className="artifact-ledger" aria-label="Document artifact ledger">
        {artifactEntries(detail).map((entry) => (
          <article data-state={entry.verified ? 'verified' : 'pending'} key={entry.label}>
            <span>{entry.label}</span>
            <strong>{entry.available ? 'AVAILABLE' : 'MISSING'}</strong>
            <code>{entry.verified ? 'IDENTITY VERIFIED' : 'NOT VERIFIED'}</code>
          </article>
        ))}
      </div>

      <dl className="document-identity-grid">
        <div><dt>Source</dt><dd>{detail.sourceKind}</dd></div>
        <div><dt>Viewer</dt><dd>{detail.viewerKind}</dd></div>
        <div><dt>Report date</dt><dd>{detail.reportDate}</dd></div>
        <div><dt>Event chains</dt><dd>{detail.eventChainIds.length}</dd></div>
        <div><dt>Parents</dt><dd>{detail.parentCount.toLocaleString()}</dd></div>
        <div><dt>Children</dt><dd>{detail.childCount.toLocaleString()}</dd></div>
      </dl>

      <section className="operation-actions" aria-label="Typed document actions">
        <header>
          <span>TYPED OPERATION PLAN</span>
          <strong>Web 只创建固定动作，不执行命令字符串</strong>
        </header>
        <div>
          <button disabled={mutationPending} onClick={() => onAction('VERIFY_PIPELINE')} type="button">
            Verify pipeline
          </button>
          <button disabled={mutationPending} onClick={() => onAction('REPARSE')} type="button">
            Queue reparse
          </button>
          <button disabled={mutationPending} onClick={() => onAction('RECHUNK')} type="button">
            Queue rechunk
          </button>
          <button disabled={mutationPending} onClick={() => onAction('REEMBED')} type="button">
            Queue re-embed
          </button>
          <button disabled={mutationPending} onClick={() => onAction('REINDEX')} type="button">
            Queue reindex
          </button>
          <button className="operation-actions__blocked" disabled={mutationPending} onClick={() => onAction('DELETE')} type="button">
            Audit delete refusal
          </button>
        </div>
        {mutationError ? <p role="alert">{mutationError}</p> : null}
        {lastOperation ? <OperationReceipt operation={lastOperation} /> : null}
      </section>

      <OperationHistory history={history} />
    </aside>
  )
}

function PipelineRail({ current }: { current: (typeof STAGES)[number] }) {
  const currentIndex = STAGES.indexOf(current)
  return (
    <ol className="pipeline-rail" aria-label="Document ingestion pipeline">
      {STAGES.map((stage, index) => {
        const state =
          stage === 'failed' && current !== 'failed'
            ? 'guard'
            : index < currentIndex
              ? 'complete'
              : index === currentIndex
                ? 'current'
                : 'pending'
        return (
          <li data-state={state} key={stage}>
            <span>{String(index + 1).padStart(2, '0')}</span>
            <strong>{stage}</strong>
          </li>
        )
      })}
    </ol>
  )
}

function OperationReceipt({ operation }: { operation: DocumentOperationDetail }) {
  return (
    <article className="operation-receipt" data-status={operation.status}>
      <span>{operation.status}</span>
      <strong>{operation.action}</strong>
      <code>{operation.operationId}</code>
      <p>{operation.publicDetail}</p>
      {operation.cliRequired ? (
        <small>
          下一步：在本地运行固定脚本并传入该 Operation ID。页面不会执行任何 Shell。
        </small>
      ) : null}
    </article>
  )
}

function OperationHistory({ history }: { history: DocumentOperationDetail[] }) {
  return (
    <section className="operation-history" aria-label="Document operation history">
      <header>
        <span>POSTGRESQL OPERATION TAPE</span>
        <strong>{history.length} records</strong>
      </header>
      {history.length === 0 ? (
        <p>尚未创建操作。Verify Pipeline 会留下第一条可审计记录。</p>
      ) : (
        <ol>
          {history.map((operation) => (
            <li key={operation.operationId}>
              <span data-status={operation.status}>{operation.status}</span>
              <strong>{operation.action}</strong>
              <time>{formatDateTime(operation.requestedAt)}</time>
              <code>{operation.traceId}</code>
              <p>{operation.publicDetail}</p>
              {operation.failureCode ? <em>{operation.failureCode}</em> : null}
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

function BoundaryCell({ label, value }: { label: string; value: string }) {
  return <div><span>{label}</span><strong>{value}</strong></div>
}

function StatusPill({ status }: { status: (typeof STAGES)[number] }) {
  return <span className="operations-status" data-status={status}>{status}</span>
}

function OperationsState({
  compact = false,
  message,
  title,
}: {
  compact?: boolean
  message?: string
  title: string
}) {
  return (
    <section className="operations-state" data-compact={compact || undefined}>
      <span>DOCUMENT OPERATIONS</span>
      <strong>{title}</strong>
      {message ? <p>{message}</p> : null}
    </section>
  )
}

function artifactEntries(detail: DocumentInventoryDetail) {
  const ledger = detail.artifactLedger
  return [
    { label: 'SOURCE', available: ledger.sourceAvailable, verified: ledger.sourceVerified },
    { label: 'VIEWER', available: ledger.viewerPdfAvailable, verified: ledger.viewerPdfVerified },
    { label: 'DOCUMENT IR', available: ledger.documentIrAvailable, verified: ledger.documentIrVerified },
    { label: 'CHUNK SET', available: ledger.chunkSetAvailable, verified: ledger.chunkSetVerified },
    { label: 'EMBEDDING', available: ledger.embeddingAvailable, verified: ledger.embeddingVerified },
    { label: 'INDEX REPORT', available: ledger.indexReportAvailable, verified: ledger.indexReportVerified },
  ]
}

function createIdempotencyKey(
  documentId: string,
  action: DocumentOperationRequest['action'],
) {
  const random = globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`
  return `m23-${documentId.slice(0, 36)}-${action.toLowerCase()}-${random}`.slice(0, 160)
}

function formatPercent(value: number) {
  return `${(value * 100).toFixed(1)}%`
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    dateStyle: 'short',
    timeStyle: 'medium',
  }).format(new Date(value))
}

function splitLabel(value: DocumentInventoryItem['split']) {
  if (value === 'final_test') return 'FINAL HOLDOUT'
  if (value === 'held_out') return 'HELD-OUT'
  return value.toUpperCase()
}

function errorMessage(error: unknown): string | null {
  if (!error) return null
  return error instanceof Error ? error.message : '文档运维请求失败。'
}
