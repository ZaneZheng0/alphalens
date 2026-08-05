import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import type {
  AgentTaskHistoryResponse,
  AgentTaskSnapshot,
} from './agentApi'
import { TaskHistoryPanel } from './TaskHistoryPanel'

afterEach(cleanup)

it('exposes lineage navigation, rerun, and failed-step retry actions', () => {
  const onOpenTask = vi.fn()
  const onRerun = vi.fn()
  const onRetryFailedStep = vi.fn()
  render(
    <TaskHistoryPanel
      currentTask={failedTask}
      errorMessage={null}
      history={history}
      loading={false}
      onOpenTask={onOpenTask}
      onRefresh={vi.fn()}
      onRerun={onRerun}
      onRetryFailedStep={onRetryFailedStep}
      operationError={null}
      pendingOperation={null}
      refreshing={false}
    />,
  )

  expect(screen.getByText('RETRY_FAILED_STEP · FAILED')).toBeInTheDocument()
  expect(screen.getByText('call_03_query_market_data')).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: '重新运行' }))
  expect(onRerun).toHaveBeenCalledWith(failedTask.taskId)

  fireEvent.click(screen.getByRole('button', { name: '从失败步骤继续' }))
  expect(onRetryFailedStep).toHaveBeenCalledWith(failedTask.taskId)

  fireEvent.click(screen.getByRole('button', { name: /historical task/i }))
  expect(onOpenTask).toHaveBeenCalledWith(history.tasks[0].taskId)
})

const taskId = `task_${'1'.repeat(32)}`
const rootTaskId = `task_${'2'.repeat(32)}`
const parentTaskId = `task_${'3'.repeat(32)}`
const submittedFilters = {
  companyCodes: ['NVDA'],
  dateFrom: null,
  dateTo: null,
  asOf: '2024-08-28',
  eventTypes: ['share_repurchase'],
  documentTypes: ['10-Q'],
  benchmark: 'SPY',
  windowSessions: 5,
}

const failedTask: AgentTaskSnapshot = {
  taskId,
  traceId: '4'.repeat(64),
  schemaVersion: '1.0',
  configVersion: 'single-agent-tools-v1',
  configFingerprint: '5'.repeat(64),
  query: 'failed research task',
  mode: 'user',
  operation: 'RETRY_FAILED_STEP',
  parentTaskId,
  rootTaskId,
  retryFromCallId: 'call_03_query_market_data',
  submittedFilters,
  queryBundle: null,
  status: 'FAILED',
  createdAt: '2026-08-05T12:00:00Z',
  startedAt: '2026-08-05T12:00:01Z',
  completedAt: '2026-08-05T12:00:02Z',
  plan: null,
  toolCalls: [
    {
      callId: 'call_03_query_market_data',
      sequence: 3,
      toolName: 'query_market_data',
      status: 'TIMED_OUT',
      arguments: {},
      result: null,
      startedAt: '2026-08-05T12:00:01Z',
      completedAt: '2026-08-05T12:00:02Z',
      durationMilliseconds: 1500,
      retryCount: 0,
      errorCode: 'agent_sql_timeout',
      errorMessage: 'SQL timed out.',
    },
  ],
  events: [
    {
      eventId: `evt_${'6'.repeat(24)}`,
      traceId: '4'.repeat(64),
      taskId,
      sequence: 1,
      schemaVersion: '1.0',
      type: 'task.failed',
      timestamp: '2026-08-05T12:00:02Z',
      payload: {},
      fingerprint: '7'.repeat(64),
    },
  ],
  latestSequence: 1,
  cancellationRequested: false,
  result: {
    outcome: 'FAILED',
    summary: 'SQL timed out.',
    marketSeries: [],
    assumptions: [],
    answerGenerationAllowed: false,
  },
  answer: null,
  citations: [],
  validation: null,
  answerRuntime: null,
  error: {
    code: 'agent_sql_timeout',
    message: 'SQL timed out.',
    traceId: '4'.repeat(64),
  },
  job: {
    status: 'FAILED',
    attempts: 1,
    maxAttempts: 3,
    recoveryCount: 0,
  },
  capabilityBoundary: {
    singleAgentStateMachineExecuted: true,
    typedToolRegistryExecuted: true,
    controlledRetrievalExecuted: true,
    documentArtifactInspected: true,
    localMarketSnapshotQueried: false,
    queryBundleNormalized: true,
    sqlMarketQueryExecuted: false,
    taskLineageAvailable: true,
    failedStepCheckpointReuse: false,
    deterministicCalculationExecuted: false,
    runtimeNetworkExecuted: false,
    arbitraryCodeExecutionEnabled: false,
    answerProviderExecuted: false,
    citationValidationCompleted: false,
    numericValidationCompleted: false,
    temporalValidationCompleted: false,
    answerGenerated: false,
    unvalidatedAnswerDeltaEmitted: false,
    durableRestartRecovery: false,
    productionApproved: false,
  },
  taskStore: 'postgresql_job_table_v1',
  limitations: ['test'],
}

const history: AgentTaskHistoryResponse = {
  tasks: [
    {
      taskId: `task_${'8'.repeat(32)}`,
      traceId: '9'.repeat(64),
      query: 'historical task',
      status: 'COMPLETED',
      createdAt: '2026-08-05T11:00:00Z',
      completedAt: '2026-08-05T11:00:03Z',
      latestSequence: 23,
      jobStatus: 'COMPLETED',
      attempts: 1,
      maxAttempts: 3,
      operation: 'CREATE',
      parentTaskId: null,
      rootTaskId: `task_${'8'.repeat(32)}`,
      retryFromCallId: null,
      submittedFilters,
      queryBundle: null,
      outcome: 'ANSWER_COMPLETED',
      errorCode: null,
    },
  ],
  returned: 1,
  taskStore: 'postgresql_job_table_v1',
}
