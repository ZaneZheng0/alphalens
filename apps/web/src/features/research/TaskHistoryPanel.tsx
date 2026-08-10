import type {
  AgentTaskHistoryResponse,
  AgentTaskSnapshot,
} from './agentApi'
import { useLocale } from '../../app/localeContext'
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
  const { text } = useLocale()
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
            <span>{text('任务操作', 'Task operations')}</span>
            <strong>
              {currentTask
                ? `${currentTask.operation} · ${currentTask.status}`
                : text('选择一条任务查看 lineage', 'Select a task to inspect lineage')}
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
                {pendingOperation === 'rerun'
                  ? text('正在重新运行…', 'Rerunning…')
                  : text('重新运行', 'Rerun')}
              </button>
              <button
                disabled={!failedCall || pendingOperation !== null}
                onClick={() => {
                  onRetryFailedStep(currentTask.taskId)
                }}
                type="button"
              >
                {pendingOperation === 'retry'
                  ? text('正在恢复 checkpoint…', 'Restoring checkpoint…')
                  : text('从失败步骤继续', 'Continue from failed step')}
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
            {text(
              '创建任务后，这里会显示 Operation、Parent/Root、Retry From、Trace 与 Job Attempt。',
              'After a task is created, this panel shows its operation, lineage, retry point, trace, and job attempts.',
            )}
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
            <span>{text('最近持久化任务', 'Recent durable tasks')}</span>
            <strong>
              {history?.returned ?? 0} {text('条记录', 'records')}
            </strong>
          </div>
          <button
            disabled={refreshing}
            onClick={onRefresh}
            type="button"
          >
            {refreshing
              ? text('刷新中…', 'Refreshing…')
              : text('刷新', 'Refresh')}
          </button>
        </header>

        {loading ? (
          <p className="task-history-panel__empty" aria-live="polite">
            {text(
              '正在读取 PostgreSQL Task History…',
              'Loading PostgreSQL task history…',
            )}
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
            {text(
              '还没有持久化研究任务。运行上方问题后会出现在这里。',
              'No durable research tasks yet. New runs will appear here.',
            )}
          </p>
        )}
      </div>
    </aside>
  )
}

function shortId(value: string) {
  return `${value.slice(0, 14)}…`
}
