import { useMutation, useQuery } from '@tanstack/react-query'
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'
import {
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router-dom'

import {
  type AgentTaskEvent,
  type AgentResearchFilters,
  type AgentTaskSnapshot,
  type AgentTaskStatus,
  type AgentToolCall,
  type AnswerValidationReport,
  type ResearchAnswer,
  type ResolvedAnswerCitation,
  cancelAgentTask,
  cloneAgentFilters,
  createAgentTask,
  DEFAULT_AGENT_FILTERS,
  DEFAULT_AGENT_QUERY,
  fetchAgentTask,
  fetchAgentTaskHistory,
  rerunAgentTask,
  retryAgentTaskFailedStep,
  streamAgentEvents,
} from './agentApi'
import {
  type AgentEventState,
  agentStateFromSnapshot,
  isTerminal,
  reconcileAgentSnapshot,
  reduceAgentEvent,
  setAgentConnection,
} from './agentReducer'
import {
  selectCitationForRoute,
} from './citationLocator'
import { MarketEventChart } from './MarketEventChart'
import { PdfCitationNavigator } from './PdfCitationNavigator'
import { QueryBundleInspector } from './QueryBundleInspector'
import {
  type AgentQuerySample,
  ResearchControls,
} from './ResearchControls'
import { ResearchApiError } from './researchApi'
import { TaskHistoryPanel } from './TaskHistoryPanel'

const AGENT_QUERY_SAMPLES: readonly AgentQuerySample[] = [
  {
    label: 'Apple · 20D event',
    query: DEFAULT_AGENT_QUERY,
    filters: DEFAULT_AGENT_FILTERS,
  },
  {
    label: 'NVIDIA · SOXX 10D',
    query:
      '截至 2024-08-28，NVIDIA 回购披露后十个交易日相对 SOXX 的超额收益是多少？',
    filters: {
      companyCodes: ['NVDA'],
      dateFrom: '2024-08-01',
      dateTo: '2024-09-30',
      asOf: '2024-08-28',
      eventTypes: ['share_repurchase'],
      documentTypes: ['10-Q'],
      benchmark: 'SOXX',
      windowSessions: 10,
    },
  },
  {
    label: 'Need As-Of',
    query: 'NVIDIA 股票回购披露后的超额收益是多少？',
    filters: {
      companyCodes: ['NVDA'],
      eventTypes: ['share_repurchase'],
      documentTypes: [],
      benchmark: 'SPY',
      windowSessions: 5,
    },
  },
  {
    label: 'Direct retrieval',
    query: 'Apple 在 2025 Q2 10-Q 中披露了哪些股票回购活动？',
    filters: {
      companyCodes: ['AAPL'],
      asOf: '2025-05-02',
      eventTypes: ['share_repurchase'],
      documentTypes: ['10-Q'],
      benchmark: 'SPY',
      windowSessions: 5,
    },
  },
]

const TOOL_LABELS: Record<AgentToolCall['toolName'], string> = {
  search_documents: '检索 Filing',
  inspect_document_artifact: '检查证据页',
  query_market_data: '读取行情快照',
  calculate_event_return: '计算事件收益',
}

const EVENT_LABELS: Record<AgentTaskEvent['type'], string> = {
  'task.created': '任务已创建',
  'task.rerun.created': '重新运行任务已创建',
  'task.retry.created': '失败步骤重试已创建',
  'task.started': '状态机启动',
  'task.recovered': 'Worker 已恢复任务',
  'job.retrying': 'Job 已安排有限重试',
  'route.selected': '路由与计划已固定',
  'retrieval.started': '检索开始',
  'tool.started': '工具开始',
  'tool.reused': '安全 checkpoint 已复用',
  'tool.completed': '工具完成',
  'tool.failed': '工具失败',
  'retrieval.completed': '检索完成',
  'context.assembled': '结果上下文已组装',
  'generation.started': '结构化答案生成开始',
  'validation.completed': '答案验证完成',
  'citation.resolved': '服务端引用已解析',
  'answer.completed': '验证后答案已完成',
  'task.completed': '任务完成',
  'task.failed': '任务失败',
  'task.cancelled': '任务取消',
}

const STATE_RAIL = [
  'QUEUED',
  'PLANNING',
  'RETRIEVING',
  'TOOL_RUNNING',
  'ASSEMBLING_CONTEXT',
  'GENERATING',
  'VALIDATING',
  'COMPLETED',
] as const

const ANSWER_SECTION_LABELS = {
  event_summary: '事件摘要',
  core_conclusion: '核心结论',
  announcement_reason: '公告原因',
  event_window_performance: '事件窗口表现',
  current_effective_version: '当前有效版本',
  risks_and_limitations: '风险与限制',
} as const

export function AgentExecutionWorkbench() {
  const [query, setQuery] = useState(DEFAULT_AGENT_QUERY)
  const [filters, setFilters] = useState<AgentResearchFilters>(() =>
    cloneAgentFilters(DEFAULT_AGENT_FILTERS),
  )
  const [eventState, setEventState] = useState<AgentEventState | null>(
    null,
  )
  const [streamMessage, setStreamMessage] = useState<string | null>(
    null,
  )
  const restoredTaskId = useRef<string | null>(null)
  const terminalHistoryRefreshedTaskId = useRef<string | null>(null)
  const navigate = useNavigate()
  const { taskId: routeTaskId } = useParams<{ taskId?: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const taskId = routeTaskId ?? null

  const snapshotQuery = useQuery({
    queryKey: ['agent-task', taskId],
    queryFn: () => {
      if (!taskId) {
        throw new Error('Agent task ID is missing')
      }
      return fetchAgentTask(taskId)
    },
    enabled: taskId !== null,
  })
  const snapshot = snapshotQuery.data
  const refetchSnapshot = snapshotQuery.refetch
  const historyQuery = useQuery({
    queryKey: ['agent-task-history'],
    queryFn: () => fetchAgentTaskHistory(12),
  })
  const refetchHistory = historyQuery.refetch
  const requestedCitationId = searchParams.get('citation')
  const citationSelection = useMemo(
    () =>
      selectCitationForRoute(
        snapshot?.citations ?? [],
        requestedCitationId,
      ),
    [requestedCitationId, snapshot?.citations],
  )
  const searchParamsValue = searchParams.toString()

  useEffect(() => {
    if (
      !snapshot ||
      snapshot.citations.length === 0 ||
      !citationSelection.routeWasSanitized ||
      !citationSelection.citationId
    ) {
      return
    }
    const next = new URLSearchParams(searchParamsValue)
    next.set('citation', citationSelection.citationId)
    setSearchParams(next, { replace: true })
  }, [
    citationSelection.citationId,
    citationSelection.routeWasSanitized,
    searchParamsValue,
    setSearchParams,
    snapshot,
  ])

  const selectAnswerCitation = useCallback(
    (citationId: string) => {
      if (
        !snapshot?.citations.some(
          (citation) => citation.citationId === citationId,
        )
      ) {
        return
      }
      const next = new URLSearchParams(searchParamsValue)
      next.set('citation', citationId)
      setSearchParams(next, { replace: true })
    },
    [searchParamsValue, setSearchParams, snapshot?.citations],
  )

  useEffect(() => {
    if (!snapshot || restoredTaskId.current === snapshot.taskId) {
      return
    }
    restoredTaskId.current = snapshot.taskId
    setQuery(snapshot.query)
    setFilters(cloneAgentFilters(snapshot.submittedFilters))
  }, [snapshot])

  const openCreatedTask = (created: {
    taskId: string
  }) => {
    setEventState(null)
    setStreamMessage(null)
    void historyQuery.refetch()
    void navigate(`/tasks/${created.taskId}`)
  }

  const createMutation = useMutation({
    mutationFn: createAgentTask,
    onSuccess: openCreatedTask,
  })

  const rerunMutation = useMutation({
    mutationFn: rerunAgentTask,
    onSuccess: openCreatedTask,
  })

  const retryMutation = useMutation({
    mutationFn: retryAgentTaskFailedStep,
    onSuccess: openCreatedTask,
  })

  const cancelMutation = useMutation({
    mutationFn: cancelAgentTask,
    onSuccess: () => {
      void refetchSnapshot()
      void historyQuery.refetch()
    },
  })

  useEffect(() => {
    if (!taskId || !snapshot || isTerminal(snapshot.status)) {
      return
    }
    const controller = new AbortController()
    let disposed = false

    const connect = async () => {
      let cursor = snapshot.latestSequence
      let attempt = 0
      while (!disposed && attempt < 4) {
        setEventState((current) =>
          current
            ? setAgentConnection(
                current,
                attempt === 0 ? 'connecting' : 'reconnecting',
              )
            : current,
        )
        try {
          await streamAgentEvents({
            taskId,
            afterSequence: cursor,
            signal: controller.signal,
            onEvent: (event) => {
              cursor = Math.max(cursor, event.sequence)
              setEventState((current) => {
                const base = reconcileAgentSnapshot(
                  current?.taskId === snapshot.taskId ? current : null,
                  snapshot,
                )
                return reduceAgentEvent(base, event)
              })
              if (
                event.type === 'route.selected' ||
                event.type === 'answer.completed' ||
                event.type === 'task.completed' ||
                event.type === 'task.failed' ||
                event.type === 'task.cancelled'
              ) {
                void refetchSnapshot()
              }
            },
          })
          if (!disposed) {
            setStreamMessage(null)
            await refetchSnapshot()
          }
          return
        } catch (error) {
          if (controller.signal.aborted || disposed) {
            return
          }
          attempt += 1
          setStreamMessage(
            error instanceof Error
              ? error.message
              : 'SSE 连接中断，正在恢复。',
          )
          setEventState((current) =>
            current
              ? setAgentConnection(current, 'reconnecting')
              : current,
          )
          try {
            const recovered = await fetchAgentTask(taskId)
            cursor = recovered.latestSequence
            setEventState(agentStateFromSnapshot(recovered))
            if (isTerminal(recovered.status)) {
              return
            }
          } catch {
            // The bounded retry loop exposes the final recovery failure below.
          }
          await delay(250 * attempt)
        }
      }
      if (!disposed) {
        setEventState((current) =>
          current ? setAgentConnection(current, 'failed') : current,
        )
      }
    }

    void connect()
    return () => {
      disposed = true
      controller.abort()
    }
  }, [refetchSnapshot, snapshot, taskId])

  useEffect(() => {
    if (!eventState?.gapDetected || !taskId) {
      return
    }
    void refetchSnapshot().then((result) => {
      if (!result.data) {
        return
      }
      setEventState((current) =>
        reconcileAgentSnapshot(current, result.data),
      )
    })
  }, [eventState?.gapDetected, refetchSnapshot, taskId])

  const resolvedEventState =
    snapshot
      ? reconcileAgentSnapshot(
          eventState?.taskId === taskId ? eventState : null,
          snapshot,
        )
      : eventState?.taskId === taskId
        ? eventState
        : null
  const visibleStatus =
    resolvedEventState?.status ?? snapshot?.status ?? null
  const visibleEvents =
    resolvedEventState?.events ?? snapshot?.events ?? []
  const visibleToolCalls =
    resolvedEventState?.toolCalls ?? snapshot?.toolCalls ?? []
  const running = visibleStatus !== null && !isTerminal(visibleStatus)
  const statePosition = stateRailPosition(visibleStatus)

  useEffect(() => {
    if (
      !taskId ||
      !visibleStatus ||
      !isTerminal(visibleStatus) ||
      terminalHistoryRefreshedTaskId.current === taskId
    ) {
      return
    }
    terminalHistoryRefreshedTaskId.current = taskId
    void refetchHistory()
  }, [refetchHistory, taskId, visibleStatus])

  const eventStats = useMemo(
    () => ({
      count: visibleEvents.length,
      lastSequence:
        resolvedEventState?.lastSequence ?? snapshot?.latestSequence ?? 0,
      duplicates: resolvedEventState?.duplicateCount ?? 0,
    }),
    [
      resolvedEventState?.duplicateCount,
      resolvedEventState?.lastSequence,
      snapshot?.latestSequence,
      visibleEvents.length,
    ],
  )

  const handleSubmit = () => {
    if (query.trim()) {
      createMutation.mutate({
        query: query.trim(),
        filters: cloneAgentFilters(filters),
      })
    }
  }
  const pendingOperation = rerunMutation.isPending
    ? 'rerun'
    : retryMutation.isPending
      ? 'retry'
      : null
  const operationError = rerunMutation.isError
    ? formatApiError(rerunMutation.error)
    : retryMutation.isError
      ? formatApiError(retryMutation.error)
      : null

  return (
    <section className="agent-workbench" aria-labelledby="agent-title">
      <header className="agent-workbench__masthead">
        <div className="agent-workbench__thesis">
          <p>M18 / research controls + SQL market oscilloscope</p>
          <h1 id="agent-title">
            把研究条件钉在任务上，
            <span>再让答案、行情和证据沿同一条时间轴到达。</span>
          </h1>
          <p>
            Structured Controls 先形成可审计 QueryBundle；独立 Worker
            再通过只读 SQL、四个 Typed Tools 与服务端权威行情序列完成研究。
            浏览器只负责探索，不重新计算最终收益。
          </p>
          <div className="agent-boundary-stamp" aria-label="Agent 安全边界">
            <span>4 calls max</span>
            <span>read-only SQL</span>
            <span>server-owned citations</span>
            <span>1–20 sessions</span>
            <span>lineage + retry</span>
            <span>server chart series</span>
          </div>
        </div>

        <div className="agent-workbench__control-column">
          <ResearchControls
            disabled={false}
            filters={filters}
            onChangeFilters={setFilters}
            onChangeQuery={setQuery}
            onSelectSample={(sample) => {
              setQuery(sample.query)
              setFilters(cloneAgentFilters(sample.filters))
            }}
            onSubmit={handleSubmit}
            pending={createMutation.isPending}
            query={query}
            samples={AGENT_QUERY_SAMPLES}
          />
          {createMutation.isError ? (
            <p className="agent-inline-error" role="alert">
              {formatApiError(createMutation.error)}
            </p>
          ) : null}
        </div>
      </header>

      <div className="agent-tool-chain" aria-label="固定工具执行顺序">
        {(
          [
            'search_documents',
            'inspect_document_artifact',
            'query_market_data',
            'calculate_event_return',
          ] as const
        ).map((tool, index) => (
          <div key={tool}>
            <i>{String(index + 1).padStart(2, '0')}</i>
            <span>{tool}</span>
            <strong>{TOOL_LABELS[tool]}</strong>
          </div>
        ))}
      </div>

      <TaskHistoryPanel
        currentTask={snapshot ?? null}
        errorMessage={
          historyQuery.isError
            ? formatApiError(historyQuery.error)
            : null
        }
        history={historyQuery.data}
        loading={historyQuery.isPending}
        onOpenTask={(nextTaskId) => {
          void navigate(`/tasks/${nextTaskId}`)
        }}
        onRefresh={() => {
          void historyQuery.refetch()
        }}
        onRerun={(currentTaskId) => {
          rerunMutation.mutate(currentTaskId)
        }}
        onRetryFailedStep={(currentTaskId) => {
          retryMutation.mutate(currentTaskId)
        }}
        operationError={operationError}
        pendingOperation={pendingOperation}
        refreshing={historyQuery.isFetching}
      />

      {!taskId ? (
        <AgentEmptyState />
      ) : snapshotQuery.isPending ? (
        <div className="agent-task-loading" aria-live="polite">
          正在读取 Task Snapshot 与事件游标…
        </div>
      ) : snapshotQuery.isError ? (
        <div className="agent-task-error" role="alert">
          <strong>Task Snapshot 无法读取</strong>
          <p>{formatApiError(snapshotQuery.error)}</p>
        </div>
      ) : snapshot ? (
        <div className="agent-task-shell">
          <div className="agent-task-heading">
            <div>
              <span data-status={visibleStatus ?? 'QUEUED'}>
                {visibleStatus}
              </span>
              <strong>{snapshot.result?.outcome ?? 'TASK IN FLIGHT'}</strong>
            </div>
            <dl>
              <div>
                <dt>Operation</dt>
                <dd>{snapshot.operation}</dd>
              </div>
              <div>
                <dt>Task</dt>
                <dd>{snapshot.taskId.slice(0, 18)}…</dd>
              </div>
              <div>
                <dt>Trace</dt>
                <dd>{snapshot.traceId.slice(0, 12)}</dd>
              </div>
              <div>
                <dt>SSE</dt>
                <dd>{resolvedEventState?.connection ?? 'snapshot'}</dd>
              </div>
              <div>
                <dt>Cursor</dt>
                <dd>#{eventStats.lastSequence}</dd>
              </div>
              {snapshot.job ? (
                <>
                  <div>
                    <dt>Job</dt>
                    <dd>{snapshot.job.status}</dd>
                  </div>
                  <div>
                    <dt>Attempt</dt>
                    <dd>
                      {snapshot.job.attempts}/{snapshot.job.maxAttempts}
                    </dd>
                  </div>
                </>
              ) : null}
            </dl>
            {running ? (
              <button
                disabled={cancelMutation.isPending}
                onClick={() => {
                  cancelMutation.mutate(snapshot.taskId)
                }}
                type="button"
              >
                {cancelMutation.isPending ? '正在取消…' : '取消任务'}
              </button>
            ) : null}
          </div>

          {snapshot.job ? (
            <div
              className="agent-durability-strip"
              data-status={snapshot.job.status}
              role="status"
            >
              <span>POSTGRESQL DURABLE</span>
              <p>
                Job {snapshot.job.status.toLowerCase()} · attempt{' '}
                {snapshot.job.attempts}/{snapshot.job.maxAttempts} ·{' '}
                recovered {snapshot.job.recoveryCount}
              </p>
              <code>at-least-once · lease fenced · replayable</code>
            </div>
          ) : null}

          {streamMessage || resolvedEventState?.gapDetected ? (
            <div className="agent-recovery-banner" role="status">
              <span>RECONNECT</span>
              <p>
                {resolvedEventState?.gapDetected
                  ? '检测到 Sequence Gap，正在重新读取 Task Snapshot。'
                  : streamMessage}
              </p>
            </div>
          ) : null}

          {cancelMutation.isError ? (
            <div className="agent-task-error" role="alert">
              <strong>取消请求未完成</strong>
              <p>{formatApiError(cancelMutation.error)}</p>
            </div>
          ) : null}

          {snapshot.error ? (
            <div className="agent-task-error" role="alert">
              <strong>{snapshot.error.code}</strong>
              <p>{snapshot.error.message}</p>
              <code>
                Trace ID: {snapshot.error.traceId ?? snapshot.traceId}
              </code>
            </div>
          ) : null}

          <QueryBundleInspector
            bundle={snapshot.queryBundle ?? null}
            query={snapshot.query}
            submittedFilters={snapshot.submittedFilters}
          />

          <ol className="agent-state-rail" aria-label="Agent 状态机">
            {STATE_RAIL.map((state, index) => (
              <li
                data-state={
                  index < statePosition
                    ? 'completed'
                    : index === statePosition
                      ? 'active'
                      : 'pending'
                }
                key={state}
              >
                <i>{String(index + 1).padStart(2, '0')}</i>
                <span>{state}</span>
              </li>
            ))}
          </ol>

          <div className="agent-task-grid">
            <section
              className="agent-tool-cards"
              aria-label="Agent Tool Calls"
            >
              <header>
                <div>
                  <span>Typed Tool Registry</span>
                  <strong>
                    {visibleToolCalls.filter(
                      (call) => call.status === 'COMPLETED',
                    ).length}{' '}
                    / 4 completed
                  </strong>
                </div>
                <code>
                  retry{' '}
                  {Math.max(
                    0,
                    ...visibleToolCalls.map((call) => call.retryCount),
                  )}{' '}
                  · max calls 4
                </code>
              </header>

              <div>
                {visibleToolCalls.length > 0
                  ? visibleToolCalls.map((call) => (
                      <ToolCallCard call={call} key={call.callId} />
                    ))
                  : snapshot.plan?.toolCalls.map((call) => (
                      <article
                        className="agent-tool-card"
                        data-status="PENDING"
                        key={call.callId}
                      >
                        <header>
                          <i>{String(call.sequence).padStart(2, '0')}</i>
                          <div>
                            <span>{call.toolName}</span>
                            <strong>
                              {TOOL_LABELS[call.toolName]}
                            </strong>
                          </div>
                          <em>PENDING</em>
                        </header>
                        <p>{call.purpose}</p>
                      </article>
                    ))}
              </div>
            </section>

            <aside className="agent-event-tape" aria-label="SSE Event Tape">
              <header>
                <div>
                  <span>SSE event tape</span>
                  <strong>{eventStats.count} immutable events</strong>
                </div>
                <code>
                  dup {eventStats.duplicates} · gap{' '}
                  {resolvedEventState?.gapDetected ? 'yes' : 'no'}
                </code>
              </header>
              <ol>
                {visibleEvents.map((event) => (
                  <li data-type={event.type} key={event.eventId}>
                    <i>{String(event.sequence).padStart(2, '0')}</i>
                    <div>
                      <strong>{EVENT_LABELS[event.type]}</strong>
                      <code>{event.type}</code>
                    </div>
                    <time>
                      {new Date(event.timestamp).toLocaleTimeString(
                        'zh-CN',
                        {
                          hour12: false,
                          minute: '2-digit',
                          second: '2-digit',
                        },
                      )}
                    </time>
                  </li>
                ))}
              </ol>
            </aside>
          </div>

          {snapshot.result ? (
            <AgentResultPanel
              onSelectCitation={selectAnswerCitation}
              selectedCitationId={citationSelection.citationId}
              snapshot={snapshot}
            />
          ) : null}
        </div>
      ) : null}
    </section>
  )
}

function AgentEmptyState() {
  return (
    <div className="agent-flight-recorder" aria-label="Agent 尚未运行">
      <div>
        <span>FLIGHT RECORDER ARMED</span>
        <strong>等待一条文档 + 行情联合问题</strong>
      </div>
      <svg aria-hidden="true" viewBox="0 0 900 120">
        <path d="M0 70H110L130 70L146 28L170 104L195 54L215 70H350L370 70L390 40L408 88L430 70H560L580 70L598 18L620 108L640 70H900" />
      </svg>
      <p>
        运行后，这条事件带会记录 Task、Route、Tool、Context 和终态；
        它展示公开操作，不展示隐藏思维链。
      </p>
    </div>
  )
}

function ToolCallCard({ call }: { call: AgentToolCall }) {
  return (
    <article className="agent-tool-card" data-status={call.status}>
      <header>
        <i>{String(call.sequence).padStart(2, '0')}</i>
        <div>
          <span>{call.toolName}</span>
          <strong>{TOOL_LABELS[call.toolName]}</strong>
        </div>
        <em>{call.status}</em>
      </header>
      <dl>
        <div>
          <dt>Duration</dt>
          <dd>
            {call.durationMilliseconds === null
              ? '—'
              : `${call.durationMilliseconds.toFixed(2)}ms`}
          </dd>
        </div>
        <div>
          <dt>Retry</dt>
          <dd>{call.retryCount}</dd>
        </div>
      </dl>
      <details>
        <summary>Typed arguments</summary>
        <pre>{JSON.stringify(call.arguments, null, 2)}</pre>
      </details>
      {call.result ? <ToolResultSummary call={call} /> : null}
      {call.errorMessage ? (
        <p className="agent-tool-card__error">{call.errorMessage}</p>
      ) : null}
    </article>
  )
}

function ToolResultSummary({ call }: { call: AgentToolCall }) {
  const result = call.result
  if (!result) {
    return null
  }
  if (call.toolName === 'search_documents') {
    const evidence = readArray(result.evidence)
    const selectedEvidenceId = readString(
      result.selected_evidence_id,
    )
    return (
      <div className="agent-tool-result">
        <span>{readString(result.current_document_id)}</span>
        <strong>
          {evidence.length} Evidence · selected {selectedEvidenceId}
        </strong>
        <code title={readString(result.evidence_selection_strategy)}>
          {readString(result.evidence_selection_strategy)}
        </code>
      </div>
    )
  }
  if (call.toolName === 'inspect_document_artifact') {
    return (
      <div className="agent-tool-result">
        <span>{readString(result.evidence_id)}</span>
        <strong>PDF {readNumber(result.page_number)}</strong>
        <code>{readString(result.block_id).slice(-18)}</code>
      </div>
    )
  }
  if (call.toolName === 'query_market_data') {
    return (
      <div className="agent-tool-result">
        <span>
          {readString(result.symbol)} / {readString(result.benchmark)}
        </span>
        <strong>
          {readArray(result.observations).length} aligned sessions
        </strong>
        <code>{readString(result.dataset_fingerprint).slice(0, 12)}</code>
      </div>
    )
  }
  return (
    <div className="agent-tool-result">
      <span>Deterministic excess return</span>
      <strong>{formatPercent(readNumber(result.excess_return))}</strong>
      <code>{readString(result.method)}</code>
    </div>
  )
}

function AgentResultPanel({
  onSelectCitation,
  selectedCitationId,
  snapshot,
}: {
  onSelectCitation: (citationId: string) => void
  selectedCitationId: string | null
  snapshot: AgentTaskSnapshot
}) {
  const result = snapshot.result
  if (!result) {
    return null
  }
  const answerReady =
    snapshot.answer !== null &&
    snapshot.validation?.status === 'PASS' &&
    snapshot.answerRuntime !== null
  const hasMarketResult =
    typeof result.excessReturn === 'number' &&
    typeof result.symbol === 'string' &&
    typeof result.benchmark === 'string'
  return (
    <section
      className="agent-result-panel"
      aria-label="Validated Agent tool result"
    >
      <header>
        <div>
          <span>
            {answerReady
              ? 'Validated ResearchAnswer · atomic snapshot'
              : 'Validated tool result · answer not accepted'}
          </span>
          <strong>{result.outcome}</strong>
        </div>
        <code>
          {(snapshot.answerRuntime?.configFingerprint ??
            snapshot.configFingerprint
          ).slice(0, 12)}
        </code>
      </header>
      {hasMarketResult ? (
        <div className="agent-return-ledger">
          <div>
            <span>{result.symbol} return</span>
            <strong>{formatPercent(result.symbolReturn ?? 0)}</strong>
          </div>
          <div>
            <span>{result.benchmark} return</span>
            <strong>{formatPercent(result.benchmarkReturn ?? 0)}</strong>
          </div>
          <div>
            <span>Excess return</span>
            <strong>{formatPercent(result.excessReturn ?? 0)}</strong>
          </div>
          <div>
            <span>Window</span>
            <strong>
              {result.baselineDate} → {result.endDate}
            </strong>
          </div>
        </div>
      ) : null}
      <div className="agent-result-copy">
        <p>{result.summary}</p>
        <div>
          {result.documentId ? <span>{result.documentId}</span> : null}
          {result.evidenceId ? (
            <span>
              {result.evidenceId} · PDF {result.evidencePageNumber}
            </span>
          ) : null}
          <span>
            answer generated: {snapshot.answer ? 'true' : 'false'}
          </span>
          <span>
            answer delta:{' '}
            {snapshot.answerRuntime?.unvalidatedAnswerDeltaEmitted
              ? 'true'
              : 'false'}
          </span>
          <span>
            durable restart recovery:{' '}
            {snapshot.capabilityBoundary.durableRestartRecovery
              ? 'true'
              : 'false'}
          </span>
        </div>
      </div>
      {hasMarketResult ? (
        <div className="agent-calculation-disclosure">
          <dl>
            <div>
              <dt>{result.symbol} prices</dt>
              <dd>
                {formatPrice(result.symbolStartPrice)} →{' '}
                {formatPrice(result.symbolEndPrice)}
              </dd>
            </div>
            <div>
              <dt>{result.benchmark} prices</dt>
              <dd>
                {formatPrice(result.benchmarkStartPrice)} →{' '}
                {formatPrice(result.benchmarkEndPrice)}
              </dd>
            </div>
            <div>
              <dt>Adjustment</dt>
              <dd>{result.adjustmentType ?? '—'}</dd>
            </div>
            <div>
              <dt>Missing sessions</dt>
              <dd>{result.missingSessionPolicy ?? '—'}</dd>
            </div>
          </dl>
          <code>{result.formula ?? 'Formula unavailable'}</code>
        </div>
      ) : null}
      {hasMarketResult ? (
        <MarketEventChart
          benchmark={result.benchmark ?? '—'}
          endDate={result.endDate}
          marketQuery={result.marketQuery}
          marketSeries={result.marketSeries}
          symbol={result.symbol ?? '—'}
          windowSessions={result.windowSessions}
        />
      ) : null}
      {answerReady && snapshot.answer && snapshot.validation ? (
        <ValidatedResearchAnswerPanel
          answer={snapshot.answer}
          citations={snapshot.citations}
          onSelectCitation={onSelectCitation}
          runtime={snapshot.answerRuntime}
          selectedCitationId={selectedCitationId}
          validation={snapshot.validation}
        />
      ) : snapshot.validation?.status === 'FAIL' ? (
        <AnswerValidationFailure validation={snapshot.validation} />
      ) : null}
    </section>
  )
}

function ValidatedResearchAnswerPanel({
  answer,
  citations,
  onSelectCitation,
  runtime,
  selectedCitationId,
  validation,
}: {
  answer: ResearchAnswer
  citations: ResolvedAnswerCitation[]
  onSelectCitation: (citationId: string) => void
  runtime: NonNullable<AgentTaskSnapshot['answerRuntime']>
  selectedCitationId: string | null
  validation: AnswerValidationReport
}) {
  const sections = [
    ['event_summary', answer.eventSummary],
    ['core_conclusion', answer.coreConclusion],
    ['announcement_reason', answer.announcementReason],
    ['event_window_performance', answer.eventWindowPerformance],
    ['current_effective_version', answer.currentEffectiveVersion],
    ['risks_and_limitations', answer.risksAndLimitations.join('\n')],
  ] as const

  return (
    <div
      className="validated-answer"
      aria-label="Validated ResearchAnswer"
    >
      <div className="validated-answer__runtime">
        <div>
          <span>Answer Provider</span>
          <strong>{runtime.providerId}</strong>
        </div>
        <div>
          <span>Model called</span>
          <strong>{runtime.modelCalled ? 'yes' : 'no'}</strong>
        </div>
        <div>
          <span>Validation</span>
          <strong>{validation.status}</strong>
        </div>
        <div>
          <span>Result</span>
          <strong>{runtime.resultFingerprint.slice(0, 12)}</strong>
        </div>
      </div>

      <div className="validated-answer__sections">
        {sections.map(([section, text]) => (
          <article
            className={
              section === 'core_conclusion'
                ? 'validated-answer__section is-featured'
                : 'validated-answer__section'
            }
            key={section}
          >
            <span>{ANSWER_SECTION_LABELS[section]}</span>
            <p>{text}</p>
          </article>
        ))}
      </div>

      <section className="validated-answer__claims" aria-label="Answer Claims">
        <header>
          <div>
            <span>Claim-Level Citation</span>
            <strong>{answer.claims.length} supported claims</strong>
          </div>
          <code>{citations.length} server-resolved citations</code>
        </header>
        <div>
          {answer.claims.map((claim) => (
            <article className="validated-claim" key={claim.claimId}>
              <header>
                <div>
                  <span>{ANSWER_SECTION_LABELS[claim.section]}</span>
                  <strong>{claim.claimId}</strong>
                </div>
                <em>{claim.supportStatus}</em>
              </header>
              <p>{claim.text}</p>
              <div className="validated-claim__citations">
                {citations
                  .filter((citation) =>
                    claim.citationIds.includes(citation.citationId),
                  )
                  .map((citation) => (
                    <CitationDisclosure
                      citation={citation}
                      key={citation.citationId}
                      onSelectCitation={onSelectCitation}
                      selected={
                        citation.citationId === selectedCitationId
                      }
                    />
                  ))}
              </div>
            </article>
          ))}
        </div>
      </section>

      <PdfCitationNavigator
        citations={citations}
        onSelectCitation={onSelectCitation}
        selectedCitationId={selectedCitationId}
      />

      <ValidationLedger validation={validation} />
    </div>
  )
}

function CitationDisclosure({
  citation,
  onSelectCitation,
  selected,
}: {
  citation: ResolvedAnswerCitation
  onSelectCitation: (citationId: string) => void
  selected: boolean
}) {
  const locator =
    citation.locatorType === 'pdf_source'
      ? `${citation.evidenceId} · PDF ${citation.pageNumber}`
      : `${citation.evidenceId} · calculation`
  return (
    <div className="citation-disclosure" data-selected={selected}>
      <button
        aria-pressed={selected}
        onClick={() => {
          onSelectCitation(citation.citationId)
        }}
        type="button"
      >
        <span>{locator}</span>
        <strong>{selected ? 'OPEN IN EVIDENCE DESK' : 'INSPECT'}</strong>
      </button>
      <blockquote>{citation.quote}</blockquote>
      <code>
        {citation.locatorType === 'pdf_source'
          ? `${citation.blockId} · ${citation.bbox.length} bbox`
          : citation.calculationMethod}
      </code>
    </div>
  )
}

function ValidationLedger({
  validation,
}: {
  validation: AnswerValidationReport
}) {
  const passed = validation.checks.filter(
    (check) => check.status === 'PASS',
  ).length
  return (
    <details className="answer-validation-ledger" open>
      <summary>
        <span>Validation ledger</span>
        <strong>
          {passed}/{validation.checks.length} passed
        </strong>
        <code>{validation.fingerprint.slice(0, 12)}</code>
      </summary>
      <ol>
        {validation.checks.map((check, index) => (
          <li data-status={check.status} key={`${check.code}-${index}`}>
            <i>{String(index + 1).padStart(2, '0')}</i>
            <div>
              <strong>{check.code}</strong>
              <span>{check.message}</span>
            </div>
            <em>{check.validator}</em>
          </li>
        ))}
      </ol>
    </details>
  )
}

function AnswerValidationFailure({
  validation,
}: {
  validation: AnswerValidationReport
}) {
  return (
    <div className="answer-validation-failure" role="alert">
      <span>FAIL CLOSED</span>
      <strong>候选答案未进入 ResearchAnswer</strong>
      <p>
        {validation.failedCodes.length > 0
          ? validation.failedCodes.join(' · ')
          : '服务端验证未通过。'}
      </p>
    </div>
  )
}

function stateRailPosition(status: AgentTaskStatus | null) {
  if (!status) {
    return -1
  }
  if (
    status === 'PARTIAL' ||
    status === 'FAILED' ||
    status === 'CANCELLED'
  ) {
    return STATE_RAIL.length - 1
  }
  return Math.max(
    STATE_RAIL.findIndex((candidate) => candidate === status),
    0,
  )
}

function readString(value: unknown) {
  return typeof value === 'string' ? value : '—'
}

function readNumber(value: unknown) {
  return typeof value === 'number' ? value : 0
}

function readArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : []
}

function formatPercent(value: number) {
  return `${(value * 100).toFixed(2)}%`
}

function formatPrice(value: number | null | undefined) {
  return typeof value === 'number' ? value.toFixed(2) : '—'
}

function formatApiError(error: unknown) {
  if (error instanceof ResearchApiError) {
    return error.traceId
      ? `${error.message} · Trace ID ${error.traceId}`
      : error.message
  }
  return error instanceof Error ? error.message : '未知任务错误。'
}

function delay(milliseconds: number) {
  return new Promise((resolve) => {
    window.setTimeout(resolve, milliseconds)
  })
}
