import { useMutation, useQuery } from '@tanstack/react-query'
import {
  type FormEvent,
  useEffect,
  useMemo,
  useState,
} from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import {
  type AgentTaskEvent,
  type AgentTaskSnapshot,
  type AgentTaskStatus,
  type AgentToolCall,
  cancelAgentTask,
  createAgentTask,
  DEFAULT_AGENT_QUERY,
  fetchAgentTask,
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

const AGENT_QUERY_SAMPLES = [
  {
    label: 'NVIDIA · Event return',
    query: DEFAULT_AGENT_QUERY,
  },
  {
    label: 'Apple · Event return',
    query:
      '截至 2025-05-02，Apple 在 FY2025 Q2 10-Q 披露回购后，未来两个交易日相对 SPY 的超额收益是多少？',
  },
  {
    label: 'Need event date',
    query: 'NVIDIA 股票回购披露后的超额收益是多少？',
  },
  {
    label: 'Direct retrieval',
    query: 'Apple 在 2025 Q2 10-Q 中披露了哪些股票回购活动？',
  },
] as const

const TOOL_LABELS: Record<AgentToolCall['toolName'], string> = {
  search_documents: '检索 Filing',
  inspect_document_artifact: '检查证据页',
  query_market_data: '读取行情快照',
  calculate_event_return: '计算事件收益',
}

const EVENT_LABELS: Record<AgentTaskEvent['type'], string> = {
  'task.created': '任务已创建',
  'task.started': '状态机启动',
  'route.selected': '路由与计划已固定',
  'retrieval.started': '检索开始',
  'tool.started': '工具开始',
  'tool.completed': '工具完成',
  'tool.failed': '工具失败',
  'retrieval.completed': '检索完成',
  'context.assembled': '结果上下文已组装',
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
  'COMPLETED',
] as const

export function AgentExecutionWorkbench() {
  const [query, setQuery] = useState(DEFAULT_AGENT_QUERY)
  const [eventState, setEventState] = useState<AgentEventState | null>(
    null,
  )
  const [streamMessage, setStreamMessage] = useState<string | null>(
    null,
  )
  const navigate = useNavigate()
  const { taskId: routeTaskId } = useParams<{ taskId?: string }>()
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

  const createMutation = useMutation({
    mutationFn: createAgentTask,
    onSuccess: (created) => {
      setEventState(null)
      setStreamMessage(null)
      void navigate(`/tasks/${created.taskId}`)
    },
  })

  const cancelMutation = useMutation({
    mutationFn: cancelAgentTask,
    onSuccess: () => {
      void refetchSnapshot()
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

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (query.trim()) {
      createMutation.mutate(query.trim())
    }
  }

  return (
    <section className="agent-workbench" aria-labelledby="agent-title">
      <header className="agent-workbench__masthead">
        <div className="agent-workbench__thesis">
          <p>M14 / single Agent flight recorder</p>
          <h1 id="agent-title">
            Agent 不该只交付一句话，
            <span>它应该留下可重放的操作记录。</span>
          </h1>
          <p>
            一个显式状态机只允许四个服务端 Typed Tools。检索、证据页、
            行情快照和收益计算分别校验；SSE 只传输任务事件，
            已完成工具不会因刷新或重连再次执行。
          </p>
          <div className="agent-boundary-stamp" aria-label="Agent 安全边界">
            <span>4 calls max</span>
            <span>read-only tools</span>
            <span>no arbitrary code</span>
            <span>no answer model</span>
          </div>
        </div>

        <form onSubmit={handleSubmit}>
          <label htmlFor="agent-query">文档 + 行情联合研究问题</label>
          <textarea
            id="agent-query"
            onChange={(event) => {
              setQuery(event.target.value)
            }}
            rows={6}
            value={query}
          />
          <div className="agent-query-samples">
            {AGENT_QUERY_SAMPLES.map((sample) => (
              <button
                key={sample.label}
                onClick={() => {
                  setQuery(sample.query)
                }}
                type="button"
              >
                {sample.label}
              </button>
            ))}
          </div>
          <div className="agent-query-action">
            <div>
              <span>Execution contract</span>
              <strong>REST create → Snapshot → replayable SSE</strong>
            </div>
            <button
              disabled={createMutation.isPending || !query.trim()}
              type="submit"
            >
              {createMutation.isPending
                ? '正在创建 Task…'
                : '运行单 Agent 任务'}
            </button>
          </div>
          {createMutation.isError ? (
            <p className="agent-inline-error" role="alert">
              {createMutation.error.message}
            </p>
          ) : null}
        </form>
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

      {!taskId ? (
        <AgentEmptyState />
      ) : snapshotQuery.isPending ? (
        <div className="agent-task-loading" aria-live="polite">
          正在读取 Task Snapshot 与事件游标…
        </div>
      ) : snapshotQuery.isError ? (
        <div className="agent-task-error" role="alert">
          <strong>Task Snapshot 无法读取</strong>
          <p>{snapshotQuery.error.message}</p>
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
                <code>retry 0 · max calls 4</code>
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
            <AgentResultPanel snapshot={snapshot} />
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
  snapshot,
}: {
  snapshot: AgentTaskSnapshot
}) {
  const result = snapshot.result
  if (!result) {
    return null
  }
  return (
    <section
      className="agent-result-panel"
      aria-label="Validated Agent tool result"
    >
      <header>
        <div>
          <span>Validated tool result · not a generated answer</span>
          <strong>{result.outcome}</strong>
        </div>
        <code>{snapshot.configFingerprint.slice(0, 12)}</code>
      </header>
      {result.excessReturn !== null ? (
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
            <strong>{formatPercent(result.excessReturn)}</strong>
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
          <span>answer generated: false</span>
          <span>durable restart recovery: false</span>
        </div>
      </div>
    </section>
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

function delay(milliseconds: number) {
  return new Promise((resolve) => {
    window.setTimeout(resolve, milliseconds)
  })
}
