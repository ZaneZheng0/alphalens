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
import { useLocale } from '../../app/localeContext'
import { MarketEventChart } from './MarketEventChart'
import { PdfCitationNavigator } from './PdfCitationNavigator'
import { QueryBundleInspector } from './QueryBundleInspector'
import {
  type AgentQuerySample,
  ResearchControls,
} from './ResearchControls'
import { ResearchApiError } from './researchApi'
import { TaskHistoryPanel } from './TaskHistoryPanel'

interface LocalizedAgentQuerySample {
  label: readonly [string, string]
  query: readonly [string, string]
  filters: AgentResearchFilters
}

const AGENT_QUERY_SAMPLES: readonly LocalizedAgentQuerySample[] = [
  {
    label: ['Apple · 20日事件', 'Apple · 20D event'],
    query: [
      DEFAULT_AGENT_QUERY,
      "As of 2025-05-02, what was Apple's excess return versus SPY over the 20 trading days after its share-repurchase disclosure?",
    ],
    filters: DEFAULT_AGENT_FILTERS,
  },
  {
    label: ['NVIDIA · SOXX 10日', 'NVIDIA · SOXX 10D'],
    query: [
      '截至 2024-08-28，NVIDIA 回购披露后十个交易日相对 SOXX 的超额收益是多少？',
      "As of 2024-08-28, what was NVIDIA's excess return versus SOXX over the 10 trading days after its share-repurchase disclosure?",
    ],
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
    label: ['缺少截止日期', 'Missing As-Of'],
    query: [
      'NVIDIA 股票回购披露后的超额收益是多少？',
      "What was NVIDIA's excess return after its share-repurchase disclosure?",
    ],
    filters: {
      companyCodes: ['NVDA'],
      eventTypes: ['share_repurchase'],
      documentTypes: [],
      benchmark: 'SPY',
      windowSessions: 5,
    },
  },
  {
    label: ['仅检索披露', 'Filing retrieval'],
    query: [
      'Apple 在 2025 Q2 10-Q 中披露了哪些股票回购活动？',
      'What share-repurchase activity did Apple disclose in its Q2 2025 10-Q?',
    ],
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

const TOOL_LABELS: Record<AgentToolCall['toolName'], readonly [string, string]> = {
  search_documents: ['检索 Filing', 'Find filings'],
  inspect_document_artifact: ['检查证据页', 'Verify evidence'],
  query_market_data: ['读取行情快照', 'Load market data'],
  calculate_event_return: ['计算事件收益', 'Calculate returns'],
}

const EVENT_LABELS: Record<AgentTaskEvent['type'], readonly [string, string]> = {
  'task.created': ['任务已创建', 'Task created'],
  'task.rerun.created': ['重新运行任务已创建', 'Rerun created'],
  'task.retry.created': ['失败步骤重试已创建', 'Retry created'],
  'task.started': ['状态机启动', 'State machine started'],
  'task.recovered': ['Worker 已恢复任务', 'Worker recovered task'],
  'job.retrying': ['Job 已安排有限重试', 'Bounded retry scheduled'],
  'route.selected': ['路由与计划已固定', 'Route and plan selected'],
  'retrieval.started': ['检索开始', 'Retrieval started'],
  'tool.started': ['工具开始', 'Tool started'],
  'tool.reused': ['安全 checkpoint 已复用', 'Safe checkpoint reused'],
  'tool.completed': ['工具完成', 'Tool completed'],
  'tool.failed': ['工具失败', 'Tool failed'],
  'retrieval.completed': ['检索完成', 'Retrieval completed'],
  'context.assembled': ['结果上下文已组装', 'Context assembled'],
  'generation.started': ['结构化答案生成开始', 'Answer generation started'],
  'validation.completed': ['答案验证完成', 'Answer validation completed'],
  'citation.resolved': ['服务端引用已解析', 'Citations resolved'],
  'answer.completed': ['验证后答案已完成', 'Validated answer completed'],
  'task.completed': ['任务完成', 'Task completed'],
  'task.failed': ['任务失败', 'Task failed'],
  'task.cancelled': ['任务取消', 'Task cancelled'],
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
  const { locale, text } = useLocale()
  const localeIndex = locale === 'zh-CN' ? 0 : 1
  const localizedAgentSamples = useMemo<readonly AgentQuerySample[]>(
    () =>
      AGENT_QUERY_SAMPLES.map((sample) => ({
        label: sample.label[localeIndex],
        query: sample.query[localeIndex],
        filters: sample.filters,
      })),
    [localeIndex],
  )
  const [queryDraft, setQueryDraft] = useState<{
    manualValue: string
    sampleIndex: number | null
  }>({
    manualValue: '',
    sampleIndex: 0,
  })
  const query =
    queryDraft.sampleIndex === null
      ? queryDraft.manualValue
      : AGENT_QUERY_SAMPLES[queryDraft.sampleIndex].query[localeIndex]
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
    setQueryDraft({ manualValue: snapshot.query, sampleIndex: null })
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
          <p>{text('主研究流程', 'Primary workflow')}</p>
          <h2 id="agent-title">
            {text('提出问题，得到可核验的结论。', 'Ask a question. Get a verifiable conclusion.')}
          </h2>
          <p>
            {text(
              '系统先固定当时可见的 Filing，再检索证据、读取冻结行情并完成确定性计算。答案通过验证后一次性返回，引用可以回到原始页面。',
              'AlphaLens first fixes the filings visible at the selected date, then retrieves evidence, loads frozen market data, and runs deterministic calculations. The answer is returned only after validation.',
            )}
          </p>
          <div
            className="agent-boundary-stamp"
            aria-label={text('Agent 安全边界', 'Agent safety boundaries')}
          >
            <span>{text('最多 4 个工具', '4 tools max')}</span>
            <span>{text('只读 SQL', 'Read-only SQL')}</span>
            <span>{text('服务端引用', 'Server citations')}</span>
            <span>{text('可取消与恢复', 'Cancel & recover')}</span>
          </div>
        </div>

        <div className="agent-workbench__control-column">
          <ResearchControls
            disabled={false}
            filters={filters}
            onChangeFilters={setFilters}
            onChangeQuery={(nextQuery) => {
              setQueryDraft({ manualValue: nextQuery, sampleIndex: null })
            }}
            onSelectSample={(sample) => {
              const sampleIndex = localizedAgentSamples.indexOf(sample)
              setQueryDraft({
                manualValue: sample.query,
                sampleIndex: sampleIndex >= 0 ? sampleIndex : null,
              })
              setFilters(cloneAgentFilters(sample.filters))
            }}
            onSubmit={handleSubmit}
            pending={createMutation.isPending}
            query={query}
            samples={localizedAgentSamples}
          />
          {createMutation.isError ? (
            <p className="agent-inline-error" role="alert">
              {formatApiError(createMutation.error)}
            </p>
          ) : null}
        </div>
      </header>

      <div
        className="agent-tool-chain"
        aria-label={text('固定工具执行顺序', 'Fixed tool sequence')}
      >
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
            <strong>{text(TOOL_LABELS[tool][0], TOOL_LABELS[tool][1])}</strong>
          </div>
        ))}
      </div>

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
                              {text(
                                TOOL_LABELS[call.toolName][0],
                                TOOL_LABELS[call.toolName][1],
                              )}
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
                      <strong>
                        {text(EVENT_LABELS[event.type][0], EVENT_LABELS[event.type][1])}
                      </strong>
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

      <details className="task-history-disclosure" open={taskId !== null}>
        <summary>
          <span>
            <strong>{text('最近任务与重试', 'Recent tasks & retries')}</strong>
            <small>
              {text(
                '需要时查看任务 lineage、Trace 和 checkpoint',
                'Inspect lineage, traces, and checkpoints when needed',
              )}
            </small>
          </span>
          <b>{historyQuery.data?.returned ?? 0}</b>
        </summary>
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
      </details>
    </section>
  )
}

function AgentEmptyState() {
  const { text } = useLocale()
  return (
    <div
      className="agent-flight-recorder"
      aria-label={text('Agent 尚未运行', 'Agent has not run yet')}
    >
      <div>
        <span>{text('运行后你会看到', 'What happens next')}</span>
        <strong>
          {text('检索、证据、行情与引用会沿同一任务到达。', 'Retrieval, evidence, market data, and citations arrive in one task.')}
        </strong>
      </div>
      <ol>
        <li><i>01</i><span>{text('固定 As-Of 与文档范围', 'Fix As-Of and document scope')}</span></li>
        <li><i>02</i><span>{text('检索并核验原文证据', 'Retrieve and verify source evidence')}</span></li>
        <li><i>03</i><span>{text('读取行情并确定性计算', 'Load market data and calculate')}</span></li>
        <li><i>04</i><span>{text('验证答案并解析引用', 'Validate the answer and resolve citations')}</span></li>
      </ol>
      <p>{text('不会展示隐藏思维链，也不会让模型编造 URL、页码或收益率。', 'Hidden reasoning is not exposed, and the model cannot invent URLs, pages, or return calculations.')}</p>
    </div>
  )
}

function ToolCallCard({ call }: { call: AgentToolCall }) {
  const { text } = useLocale()
  return (
    <article className="agent-tool-card" data-status={call.status}>
      <header>
        <i>{String(call.sequence).padStart(2, '0')}</i>
        <div>
          <span>{call.toolName}</span>
          <strong>
            {text(TOOL_LABELS[call.toolName][0], TOOL_LABELS[call.toolName][1])}
          </strong>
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
