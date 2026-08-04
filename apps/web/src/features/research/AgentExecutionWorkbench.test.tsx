import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  render,
  screen,
  within,
} from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'

import { AgentExecutionWorkbench } from './AgentExecutionWorkbench'
import type {
  AgentTaskEvent,
  AgentTaskSnapshot,
  AgentToolCall,
} from './agentApi'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it('renders the empty flight recorder before a task is created', () => {
  renderWorkbench('/research')

  expect(
    screen.getByLabelText('Agent 尚未运行'),
  ).toBeInTheDocument()
  expect(screen.getByText('FLIGHT RECORDER ARMED')).toBeInTheDocument()
  expect(
    screen.getByRole('button', { name: '运行单 Agent 任务' }),
  ).toBeInTheDocument()
})

it('renders four Tool Cards, replay metadata, and the structured return result', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify(completedSnapshot), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    ),
  )
  renderWorkbench(`/tasks/${completedSnapshot.taskId}`)

  expect(
    await screen.findAllByText('TOOLCHAIN_COMPLETED'),
  ).toHaveLength(2)
  const tools = screen.getByRole('region', {
    name: 'Agent Tool Calls',
  })
  expect(within(tools).getByText('4 / 4 completed')).toBeInTheDocument()
  expect(
    within(tools).getByText('calculate_event_return'),
  ).toBeInTheDocument()
  const eventTape = screen.getByLabelText('SSE Event Tape')
  expect(
    within(eventTape).getByText('2 immutable events'),
  ).toBeInTheDocument()
  expect(screen.getAllByText('-5.93%')).toHaveLength(2)
  expect(screen.getByText('answer generated: false')).toBeInTheDocument()
})

it.each([
  {
    label: 'clarification',
    status: 'PARTIAL' as const,
    outcome: 'CLARIFICATION_REQUIRED' as const,
    summary: '请提供 Filing 的明确 As-Of/发布日期。',
  },
  {
    label: 'refusal',
    status: 'PARTIAL' as const,
    outcome: 'REFUSED' as const,
    summary: 'AlphaLens 不提供买卖建议。',
  },
  {
    label: 'failure',
    status: 'FAILED' as const,
    outcome: 'FAILED' as const,
    summary: '受控检索失败，请使用 Trace ID 排查。',
  },
  {
    label: 'cancellation',
    status: 'CANCELLED' as const,
    outcome: 'CANCELLED' as const,
    summary: '任务已取消；已经完成的工具结果保留。',
  },
])('renders the $label terminal state without fabricated returns', async ({
  status,
  outcome,
  summary,
}) => {
  const snapshot = terminalSnapshot(status, outcome, summary)
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify(snapshot), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    ),
  )
  renderWorkbench(`/tasks/${snapshot.taskId}`)

  const resultPanel = await screen.findByRole('region', {
    name: 'Validated Agent tool result',
  })
  expect(
    within(resultPanel).getByText(snapshot.result?.outcome ?? ''),
  ).toBeInTheDocument()
  expect(
    within(resultPanel).getByText(snapshot.result?.summary ?? ''),
  ).toBeInTheDocument()
  expect(screen.queryByText('Excess return')).not.toBeInTheDocument()
})

function renderWorkbench(path: string) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route
            element={<AgentExecutionWorkbench />}
            path="/research"
          />
          <Route
            element={<AgentExecutionWorkbench />}
            path="/tasks/:taskId"
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const taskId = `task_${'1'.repeat(32)}`
const completedCalls: AgentToolCall[] = [
  toolCall(1, 'search_documents', {
    current_document_id: 'document_nvidia_fy2025_q2_10q',
    context_fingerprint: '2'.repeat(64),
    selected_evidence_id: 'E1',
    evidence_selection_strategy:
      'current_document_ranked_lexical_guard_v1',
    evidence: [
      {
        evidence_id: 'E1',
        retrieval_rank: 1,
        matched_event_terms: ['repurchase', 'authorization'],
      },
    ],
  }),
  toolCall(2, 'inspect_document_artifact', {
    evidence_id: 'E1',
    page_number: 20,
    block_id: 'block_document_nvidia_fy2025_q2_10q_p0020_b0021',
  }),
  toolCall(3, 'query_market_data', {
    symbol: 'NVDA',
    benchmark: 'SPY',
    dataset_fingerprint: '3'.repeat(64),
    observations: [{ date: '2024-08-28' }, { date: '2024-08-29' }],
  }),
  toolCall(4, 'calculate_event_return', {
    method: 'close_to_close_after_publication_v1',
    excess_return: -0.0593140041,
  }),
]

const completedEvents: AgentTaskEvent[] = [
  event(1, 'task.created'),
  event(2, 'task.completed'),
]

const completedSnapshot: AgentTaskSnapshot = {
  taskId,
  traceId: '4'.repeat(64),
  schemaVersion: '1.0',
  configVersion: 'single-agent-tools-v1',
  configFingerprint: '5'.repeat(64),
  query: 'query',
  mode: 'user',
  status: 'COMPLETED',
  createdAt: '2026-08-03T12:00:00Z',
  startedAt: '2026-08-03T12:00:00Z',
  completedAt: '2026-08-03T12:00:02Z',
  plan: {
    fingerprint: '6'.repeat(64),
    status: 'EXECUTE',
    route: 'agentic_mixed',
    companyCode: 'NVDA',
    documentTypes: ['10-Q'],
    eventAsOf: '2024-08-28',
    benchmark: 'SPY',
    windowSessions: 2,
    intent: 'filing_event_return',
    reasonCodes: ['ROUTE_AGENTIC_MIXED'],
    userMessage: 'planned',
    searchQuery: 'As of 2024-08-28 what did NVDA disclose?',
    toolCalls: completedCalls.map((call) => ({
      sequence: call.sequence,
      callId: call.callId,
      toolName: call.toolName,
      dependsOn: [],
      purpose: 'test',
      argumentPreview: call.arguments,
    })),
  },
  toolCalls: completedCalls,
  events: completedEvents,
  latestSequence: 2,
  cancellationRequested: false,
  result: {
    outcome: 'TOOLCHAIN_COMPLETED',
    summary: '四个受控工具已经完成。',
    companyCode: 'NVDA',
    documentId: 'document_nvidia_fy2025_q2_10q',
    documentPublishedDate: '2024-08-28',
    evidenceId: 'E1',
    evidencePageNumber: 20,
    symbol: 'NVDA',
    benchmark: 'SPY',
    windowSessions: 2,
    baselineDate: '2024-08-28',
    eventSessionDate: '2024-08-29',
    endDate: '2024-08-30',
    symbolReturn: -0.0496775472,
    benchmarkReturn: 0.0096364569,
    excessReturn: -0.0593140041,
    assumptions: ['test'],
    answerGenerationAllowed: false,
  },
  error: null,
  capabilityBoundary: {
    singleAgentStateMachineExecuted: true,
    typedToolRegistryExecuted: true,
    controlledRetrievalExecuted: true,
    documentArtifactInspected: true,
    localMarketSnapshotQueried: true,
    deterministicCalculationExecuted: true,
    runtimeNetworkExecuted: false,
    arbitraryCodeExecutionEnabled: false,
    answerGenerated: false,
    durableRestartRecovery: false,
    productionApproved: false,
  },
  taskStore: 'process_memory_replay_v1',
  limitations: ['test'],
}

function terminalSnapshot(
  status: Extract<
    AgentTaskSnapshot['status'],
    'PARTIAL' | 'FAILED' | 'CANCELLED'
  >,
  outcome: Extract<
    NonNullable<AgentTaskSnapshot['result']>['outcome'],
    'CLARIFICATION_REQUIRED' | 'REFUSED' | 'FAILED' | 'CANCELLED'
  >,
  summary: string,
): AgentTaskSnapshot {
  const terminalTaskId = `task_${
    status === 'PARTIAL'
      ? 'a'.repeat(32)
      : status === 'FAILED'
        ? 'b'.repeat(32)
        : 'c'.repeat(32)
  }`
  return {
    ...completedSnapshot,
    taskId: terminalTaskId,
    status,
    plan: {
      ...completedSnapshot.plan,
      status:
        outcome === 'REFUSED'
          ? 'REFUSED'
          : outcome === 'CLARIFICATION_REQUIRED'
            ? 'CLARIFICATION_REQUIRED'
            : 'EXECUTE',
      toolCalls: [],
    },
    toolCalls: [],
    events: [
      event(1, 'task.created', terminalTaskId),
      event(
        2,
        status === 'FAILED'
          ? 'task.failed'
          : status === 'CANCELLED'
            ? 'task.cancelled'
            : 'task.completed',
        terminalTaskId,
      ),
    ],
    latestSequence: 2,
    cancellationRequested: status === 'CANCELLED',
    result: {
      outcome,
      summary,
      companyCode: outcome === 'REFUSED' ? null : 'NVDA',
      documentId: null,
      documentPublishedDate: null,
      evidenceId: null,
      evidencePageNumber: null,
      symbol: null,
      benchmark: null,
      windowSessions: null,
      baselineDate: null,
      eventSessionDate: null,
      endDate: null,
      symbolReturn: null,
      benchmarkReturn: null,
      excessReturn: null,
      assumptions: [],
      answerGenerationAllowed: false,
    },
    error:
      status === 'FAILED'
        ? {
            code: 'agent_test_failure',
            message: summary,
          }
        : null,
    capabilityBoundary: {
      ...completedSnapshot.capabilityBoundary,
      typedToolRegistryExecuted: false,
      controlledRetrievalExecuted: false,
      documentArtifactInspected: false,
      localMarketSnapshotQueried: false,
      deterministicCalculationExecuted: false,
    },
  }
}

function toolCall(
  sequence: number,
  toolName: AgentToolCall['toolName'],
  result: Record<string, unknown>,
): AgentToolCall {
  return {
    callId: `call_0${sequence}_${toolName}`,
    sequence,
    toolName,
    status: 'COMPLETED',
    arguments: { typed: true },
    result,
    startedAt: '2026-08-03T12:00:00Z',
    completedAt: '2026-08-03T12:00:01Z',
    durationMilliseconds: 12.5,
    retryCount: 0,
    errorCode: null,
    errorMessage: null,
  }
}

function event(
  sequence: number,
  type: AgentTaskEvent['type'],
  targetTaskId = taskId,
): AgentTaskEvent {
  return {
    eventId: `evt_${String(sequence).padStart(24, '0')}`,
    traceId: '4'.repeat(64),
    taskId: targetTaskId,
    sequence,
    schemaVersion: '1.0',
    type,
    timestamp: '2026-08-03T12:00:00Z',
    payload: {},
    fingerprint: '7'.repeat(64),
  }
}
