import type {
  AgentTaskHistoryResponse,
  AgentTaskSnapshot,
} from './agentApi'
import { isTerminal } from './agentReducer'

interface TaskHistoryPanelProps {
  currentTask: AgentTaskSnapshot | null
  errorMessage: string | null
  history: AgentTaskHistoryResponse | undefined
  loading: boolean
  onOpenTask: (taskId: string) => void
  onRefresh: () => void
  onRerun: (taskId: string) => void
  onRetryFailedStep: (taskId: string) => void
  operationError: string | null
  pendingOperation: 'rerun' | 'retry' | null
  refreshing: boolean
}

export function TaskHistoryPanel({
  currentTask,
  errorMessage,
  history,
  loading,
  onOpenTask,
  onRefresh,
  onRerun,
  onRetryFailedStep,
  operationError,
  pendingOperation,
  refreshing,
}: TaskHistoryPanelProps) {
  const failedCall = currentTask?.toolCalls.find(
    (call) => call.status === 'FAILED' || call.status === 'TIMED_OUT',
  )
  const canOperate = currentTask ? isTerminal(currentTask.status) : false

  return (
    <aside
      className="task-history-panel"
      aria-label="Task history and operations"
    >
      <div className="task-history-panel__operations">
        <header>
          <div>
            <span>Task operations</span>
            <strong>
              {currentTask
                ? `${currentTask.operation} · ${currentTask.status}`
                : '选择一条任务查看 lineage'}
            </strong>
          </div>
          {currentTask ? (
            <code>{currentTask.traceId.slice(0, 12)}</code>
          ) : null}
        </header>

        {currentTask ? (
          <>
            <dl>
              <div>
                <dt>Root</dt>
                <dd title={currentTask.rootTaskId}>
                  {shortId(currentTask.rootTaskId)}
                </dd>
              </div>
              <div>
                <dt>Parent</dt>
                <dd title={currentTask.parentTaskId ?? undefined}>
                  {currentTask.parentTaskId
                    ? shortId(currentTask.parentTaskId)
                    : '—'}
                </dd>
              </div>
              <div>
                <dt>Retry from</dt>
                <dd>{currentTask.retryFromCallId ?? '—'}</dd>
              </div>
              <div>
                <dt>Job attempts</dt>
                <dd>
                  {currentTask.job
                    ? `${currentTask.job.attempts}/${currentTask.job.maxAttempts}`
                    : '—'}
                </dd>
              </div>
              <div>
                <dt>Error</dt>
                <dd>{currentTask.error?.code ?? 'none'}</dd>
              </div>
            </dl>
            <div className="task-history-panel__actions">
              <button
                disabled={!canOperate || pendingOperation !== null}
                onClick={() => {
                  onRerun(currentTask.taskId)
                }}
                type="button"
              >
                {pendingOperation === 'rerun' ? '正在重新运行…' : '重新运行'}
              </button>
              <button
                disabled={!failedCall || pendingOperation !== null}
                onClick={() => {
                  onRetryFailedStep(currentTask.taskId)
                }}
                type="button"
              >
                {pendingOperation === 'retry'
                  ? '正在恢复 checkpoint…'
                  : '从失败步骤继续'}
              </button>
            </div>
            {failedCall ? (
              <p className="task-history-panel__checkpoint">
                Retry target: {failedCall.callId} · only validated earlier
                checkpoints may be reused.
              </p>
            ) : null}
          </>
        ) : (
          <p className="task-history-panel__empty">
            创建任务后，这里会显示 Operation、Parent/Root、Retry From、Trace
            与 Job Attempt。
          </p>
        )}

        {operationError ? (
          <p className="agent-inline-error" role="alert">
            {operationError}
          </p>
        ) : null}
      </div>

      <div className="task-history-panel__history">
        <header>
          <div>
            <span>Recent durable tasks</span>
            <strong>{history?.returned ?? 0} records</strong>
          </div>
          <button
            disabled={refreshing}
            onClick={onRefresh}
            type="button"
          >
            {refreshing ? '刷新中…' : '刷新'}
          </button>
        </header>

        {loading ? (
          <p className="task-history-panel__empty" aria-live="polite">
            正在读取 PostgreSQL Task History…
          </p>
        ) : errorMessage ? (
          <p className="agent-inline-error" role="alert">
            {errorMessage}
          </p>
        ) : history && Array.isArray(history.tasks) && history.tasks.length > 0 ? (
          <ol aria-label="Recent Agent tasks">
            {history.tasks.map((task) => (
              <li
                data-current={task.taskId === currentTask?.taskId}
                data-status={task.status}
                key={task.taskId}
              >
                <button
                  aria-current={
                    task.taskId === currentTask?.taskId ? 'page' : undefined
                  }
                  onClick={() => {
                    onOpenTask(task.taskId)
                  }}
                  type="button"
                >
                  <span>
                    <i>{task.operation}</i>
                    <strong>{task.status}</strong>
                  </span>
                  <p>{task.query}</p>
                  <small>
                    {task.queryBundle?.companyCode ?? '—'} ·{' '}
                    {task.queryBundle?.benchmark ?? '—'} ·{' '}
                    {task.queryBundle?.windowSessions ?? '—'}D · attempt{' '}
                    {task.attempts}/{task.maxAttempts}
                  </small>
                  <code>{task.traceId.slice(0, 10)}</code>
                </button>
              </li>
            ))}
          </ol>
        ) : (
          <p className="task-history-panel__empty">
            还没有持久化研究任务。运行上方问题后会出现在这里。
          </p>
        )}
      </div>
    </aside>
  )
}

function shortId(value: string) {
  return `${value.slice(0, 14)}…`
}
