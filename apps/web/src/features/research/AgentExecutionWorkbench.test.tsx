import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
} from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'

import { LocaleProvider } from '../../app/locale'
import { useLocale } from '../../app/localeContext'
import { AgentExecutionWorkbench } from './AgentExecutionWorkbench'
import type {
  AgentTaskEvent,
  AgentTaskSnapshot,
  AgentToolCall,
} from './agentApi'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  window.localStorage.clear()
})

it('renders the empty flight recorder before a task is created', () => {
  renderWorkbench('/research')

  expect(
    screen.getByLabelText('Agent 尚未运行'),
  ).toBeInTheDocument()
  expect(screen.getByText('运行后你会看到')).toBeInTheDocument()
  expect(
    screen.getByRole('button', { name: '开始研究' }),
  ).toBeInTheDocument()
})

it('localizes the selected sample query without overwriting manual input', () => {
  renderWorkbench('/research')

  const query = screen.getByLabelText('文档 + 行情联合研究问题')
  expect(query).toHaveValue(
    '截至 2025-05-02，Apple 回购披露后二十个交易日相对 SPY 的超额收益是多少？',
  )

  fireEvent.click(screen.getByRole('button', { name: 'Switch test locale' }))
  expect(screen.getByLabelText('Filings and market research question')).toHaveValue(
    "As of 2025-05-02, what was Apple's excess return versus SPY over the 20 trading days after its share-repurchase disclosure?",
  )

  fireEvent.change(
    screen.getByLabelText('Filings and market research question'),
    { target: { value: 'Keep this manual query' } },
  )
  fireEvent.click(screen.getByRole('button', { name: 'Switch test locale' }))
  expect(screen.getByLabelText('文档 + 行情联合研究问题')).toHaveValue(
    'Keep this manual query',
  )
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
  expect(screen.getAllByText('-5.93%').length).toBeGreaterThanOrEqual(2)
  expect(screen.getByText('answer generated: false')).toBeInTheDocument()
})

it('refreshes durable history once when the selected task reaches a terminal state', async () => {
  let historyCalls = 0
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const url =
        typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.href
            : input.url
      if (url.includes('/api/v1/research/tasks/history')) {
        historyCalls += 1
        const terminal = historyCalls > 1
        return Promise.resolve(
          new Response(
            JSON.stringify({
              tasks: [
                {
                  taskId: completedSnapshot.taskId,
                  traceId: completedSnapshot.traceId,
                  query: completedSnapshot.query,
                  status: terminal ? 'COMPLETED' : 'QUEUED',
                  operation: 'CREATE',
                  parentTaskId: null,
                  rootTaskId: completedSnapshot.taskId,
                  retryFromCallId: null,
                  jobStatus: terminal ? 'COMPLETED' : 'QUEUED',
                  attemptCount: terminal ? 1 : 0,
                  maxAttempts: 3,
                  submittedFilters: completedSnapshot.submittedFilters,
                  queryBundle: terminal
                    ? completedSnapshot.queryBundle
                    : null,
                  outcome: terminal ? 'TOOLCHAIN_COMPLETED' : null,
                  createdAt: completedSnapshot.createdAt,
                  completedAt: terminal
                    ? completedSnapshot.completedAt
                    : null,
                  error: null,
                },
              ],
            }),
            {
              status: 200,
              headers: { 'Content-Type': 'application/json' },
            },
          ),
        )
      }
      return Promise.resolve(
        new Response(JSON.stringify(completedSnapshot), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      )
    }),
  )

  renderWorkbench(`/tasks/${completedSnapshot.taskId}`)

  await waitFor(() => {
    expect(historyCalls).toBe(2)
  })
  const history = screen.getByLabelText('Recent Agent tasks')
  expect(within(history).getByText('COMPLETED')).toBeInTheDocument()
  expect(within(history).queryByText('QUEUED')).not.toBeInTheDocument()
})

it('renders the validated ResearchAnswer, Claim citations, and validation ledger', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify(validatedAnswerSnapshot), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    ),
  )
  renderWorkbench(`/tasks/${validatedAnswerSnapshot.taskId}`)

  const answer = await screen.findByLabelText('Validated ResearchAnswer')
  expect(
    within(answer).getAllByText(
      'NVDA 在公告后 2 个交易日窗口内相对 SPY 的超额收益为 -5.93%。',
    ),
  ).toHaveLength(2)
  expect(within(answer).getByText('6 supported claims')).toBeInTheDocument()
  expect(
    within(answer).getByText('6 server-resolved citations'),
  ).toBeInTheDocument()
  expect(within(answer).getAllByText('E1 · PDF 20')).toHaveLength(3)
  expect(within(answer).getAllByText('C1 · calculation')).toHaveLength(3)
  expect(within(answer).getByText('2/2 passed')).toBeInTheDocument()
  expect(screen.getByText('answer generated: true')).toBeInTheDocument()
  expect(screen.getByText('answer delta: false')).toBeInTheDocument()
})

it('sanitizes Citation route state and restores calculation selection', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify(validatedAnswerSnapshot), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    ),
  )
  renderWorkbench(
    `/tasks/${validatedAnswerSnapshot.taskId}?citation=citation_unknown`,
  )

  await waitFor(() => {
    expect(screen.getByTestId('route-search')).toHaveTextContent(
      `?citation=${answerCitations[0].citationId}`,
    )
  }, { timeout: 5_000 })
  const citationRail = screen.getByLabelText('Validated Citations')
  fireEvent.click(
    within(citationRail).getByRole('button', {
      name: '02C1Calculation',
    }),
  )
  await waitFor(() => {
    expect(screen.getByTestId('route-search')).toHaveTextContent(
      `?citation=${answerCitations[1].citationId}`,
    )
  }, { timeout: 5_000 })
  expect(
    screen.getByLabelText('Calculation evidence navigator'),
  ).toBeInTheDocument()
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
    <LocaleProvider>
      <QueryClientProvider client={queryClient}>
        <LocaleToggleProbe />
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route
              element={
                <>
                  <AgentExecutionWorkbench />
                  <LocationProbe />
                </>
              }
              path="/research"
            />
            <Route
              element={
                <>
                  <AgentExecutionWorkbench />
                  <LocationProbe />
                </>
              }
              path="/tasks/:taskId"
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    </LocaleProvider>,
  )
}

function LocaleToggleProbe() {
  const { locale, setLocale } = useLocale()
  return (
    <button
      onClick={() => {
        setLocale(locale === 'zh-CN' ? 'en-US' : 'zh-CN')
      }}
      type="button"
    >
      Switch test locale
    </button>
  )
}

function LocationProbe() {
  const location = useLocation()
  return <output data-testid="route-search">{location.search}</output>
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
  operation: 'CREATE',
  parentTaskId: null,
  rootTaskId: taskId,
  retryFromCallId: null,
  submittedFilters: {
    companyCodes: ['NVDA'],
    dateFrom: '2024-08-01',
    dateTo: '2024-09-30',
    asOf: '2024-08-28',
    eventTypes: ['share_repurchase'],
    documentTypes: ['10-Q'],
    benchmark: 'SPY',
    windowSessions: 2,
  },
  queryBundle: {
    schemaVersion: '1.0',
    configVersion: 'research-controls-sql-market-v1',
    configFingerprint: 'd'.repeat(64),
    fingerprint: 'e'.repeat(64),
    rawQuery: 'query',
    companyCode: 'NVDA',
    dateFrom: '2024-08-01',
    dateTo: '2024-09-30',
    asOf: '2024-08-28',
    eventTypes: ['share_repurchase'],
    documentTypes: ['10-Q'],
    benchmark: 'SPY',
    windowSessions: 2,
    route: 'agentic_mixed',
    metadataFilter: {
      companyCodes: ['NVDA'],
      publishedFrom: '2024-08-01',
      publishedTo: '2024-09-30',
      asOf: '2024-08-28',
      eventTypes: ['share_repurchase'],
      documentTypes: ['10-Q'],
      applicableDocumentScope:
        'temporal_service_resolved_before_retrieval',
    },
    fieldSources: {
      company_code: 'filter',
      date_range: 'filter',
      as_of: 'filter',
      event_types: 'filter',
      document_types: 'filter',
      benchmark: 'filter',
      window_sessions: 'filter',
    },
    warnings: [],
  },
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
    symbolStartPrice: 125.4,
    symbolEndPrice: 119.17,
    benchmarkStartPrice: 545.39,
    benchmarkEndPrice: 550.64,
    adjustmentType: 'adjusted_close',
    formula: '(end / baseline) - 1; excess = symbol - benchmark',
    missingSessionPolicy: 'inner_join_aligned_sessions_only_v1',
    marketSeries: [
      {
        sessionIndex: 0,
        date: '2024-08-28',
        phase: 'BASELINE',
        symbolAdjustedClose: 125.4,
        benchmarkAdjustedClose: 545.39,
        symbolCumulativeReturn: 0,
        benchmarkCumulativeReturn: 0,
        excessReturn: 0,
      },
      {
        sessionIndex: 1,
        date: '2024-08-29',
        phase: 'EVENT_WINDOW',
        symbolAdjustedClose: 117.4,
        benchmarkAdjustedClose: 545.44,
        symbolCumulativeReturn: -0.06385,
        benchmarkCumulativeReturn: 0.00009,
        excessReturn: -0.06394,
      },
      {
        sessionIndex: 2,
        date: '2024-08-30',
        phase: 'EVENT_WINDOW',
        symbolAdjustedClose: 119.17,
        benchmarkAdjustedClose: 550.64,
        symbolCumulativeReturn: -0.0496775472,
        benchmarkCumulativeReturn: 0.0096364569,
        excessReturn: -0.0593140041,
      },
    ],
    marketQuery: {
      auditId: `mqa_${'1'.repeat(32)}`,
      queryTemplateId: 'aligned_adjusted_close_window_v1',
      parameterFingerprint: 'f'.repeat(64),
      readerRole: 'alphalens_market_reader',
      transactionReadOnly: true,
      statementTimeoutMilliseconds: 1500,
      rowLimit: 64,
      rowsReturned: 3,
      durationMilliseconds: 4.5,
      retryCount: 0,
    },
    assumptions: ['test'],
    answerGenerationAllowed: false,
  },
  answer: null,
  citations: [],
  validation: null,
  answerRuntime: null,
  error: null,
  capabilityBoundary: {
    singleAgentStateMachineExecuted: true,
    typedToolRegistryExecuted: true,
    controlledRetrievalExecuted: true,
    documentArtifactInspected: true,
    localMarketSnapshotQueried: true,
    queryBundleNormalized: true,
    sqlMarketQueryExecuted: true,
    taskLineageAvailable: false,
    failedStepCheckpointReuse: false,
    deterministicCalculationExecuted: true,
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
  taskStore: 'process_memory_replay_v1',
  limitations: ['test'],
}

const answerClaims = [
  ['claim_event_summary', 'event_summary', '事件摘要。', 'E1'],
  [
    'claim_core_conclusion',
    'core_conclusion',
    'NVDA 在公告后 2 个交易日窗口内相对 SPY 的超额收益为 -5.93%。',
    'C1',
  ],
  ['claim_announcement_reason', 'announcement_reason', '不扩展因果动机。', 'E1'],
  [
    'claim_event_window_performance',
    'event_window_performance',
    '从 2024-08-29 到 2024-08-30，NVDA 收益为 -4.97%。',
    'C1',
  ],
  [
    'claim_current_effective_version',
    'current_effective_version',
    'As-Of 2024-08-28 的当前 Filing 发布于 2024-08-28。',
    'E1',
  ],
  [
    'claim_risk_event_time',
    'risks_and_limitations',
    '缺少盘中发布时间，使用对齐收盘价。',
    'C1',
  ],
] as const

const answerCitations = answerClaims.map(
  ([claimId, , , evidenceId], index) => ({
    citationId: `citation_${String(index + 1).padStart(24, '0')}`,
    claimId,
    evidenceId,
    evidenceType:
      evidenceId === 'E1' ? ('document_text' as const) : ('calculation' as const),
    locatorType:
      evidenceId === 'E1' ? ('pdf_source' as const) : ('calculation_record' as const),
    documentId:
      evidenceId === 'E1' ? 'document_nvidia_fy2025_q2_10q' : null,
    blockId: evidenceId === 'E1' ? 'block_nvda_q2_p20' : null,
    pageIndex: evidenceId === 'E1' ? 19 : null,
    pageNumber: evidenceId === 'E1' ? 20 : null,
    bbox:
      evidenceId === 'E1'
        ? [{ x0: 0.1, y0: 0.2, x1: 0.9, y1: 0.5 }]
        : [],
    quote:
      evidenceId === 'E1'
        ? 'Share repurchase disclosure.'
        : 'NVDA -4.97%, SPY 0.96%, excess -5.93%.',
    contentUrl:
      evidenceId === 'E1'
        ? '/api/v1/documents/document_nvidia_fy2025_q2_10q/content'
        : null,
    calculationMethod:
      evidenceId === 'C1'
        ? 'close_to_close_after_publication_v1'
        : null,
  }),
)

const validatedAnswerSnapshot: AgentTaskSnapshot = {
  ...completedSnapshot,
  result: {
    ...completedSnapshot.result,
    outcome: 'ANSWER_COMPLETED',
    summary: '结构化 ResearchAnswer 已通过验证。',
    answerGenerationAllowed: true,
  },
  answer: {
    schemaVersion: '1.0',
    status: 'ANSWERABLE',
    eventSummary: '事件摘要。',
    coreConclusion:
      'NVDA 在公告后 2 个交易日窗口内相对 SPY 的超额收益为 -5.93%。',
    announcementReason: '不扩展因果动机。',
    eventWindowPerformance:
      '从 2024-08-29 到 2024-08-30，NVDA 收益为 -4.97%。',
    currentEffectiveVersion:
      'As-Of 2024-08-28 的当前 Filing 发布于 2024-08-28。',
    risksAndLimitations: ['缺少盘中发布时间，使用对齐收盘价。'],
    claims: answerClaims.map(([claimId, section, text, evidenceId], index) => ({
      claimId,
      section,
      text,
      evidenceIds: [evidenceId],
      citationIds: [answerCitations[index].citationId],
      supportStatus: 'SUPPORTED' as const,
    })),
    assumptions: ['test'],
    conflicts: [],
  },
  citations: answerCitations,
  validation: {
    schemaVersion: '1.0',
    status: 'PASS',
    configVersion: 'structured-answer-validation-v1',
    configFingerprint: '8'.repeat(64),
    inputFingerprint: '9'.repeat(64),
    candidateFingerprint: 'a'.repeat(64),
    checks: [
      {
        validator: 'citation',
        code: 'citation_id_allowlisted',
        status: 'PASS',
        message: 'allowlisted',
        claimId: null,
        evidenceId: null,
      },
      {
        validator: 'numeric',
        code: 'claim_percentages_supported',
        status: 'PASS',
        message: 'supported',
        claimId: 'claim_core_conclusion',
        evidenceId: 'C1',
      },
    ],
    failedCodes: [],
    fingerprint: 'b'.repeat(64),
  },
  answerRuntime: {
    configVersion: 'structured-answer-validation-v1',
    configFingerprint: '8'.repeat(64),
    providerId: 'deterministic-offline-template-v1',
    modelCalled: false,
    runtimeNetworkAccess: false,
    unvalidatedAnswerDeltaEmitted: false,
    inputFingerprint: '9'.repeat(64),
    candidateFingerprint: 'a'.repeat(64),
    resultFingerprint: 'c'.repeat(64),
  },
  events: [event(1, 'task.created'), event(2, 'answer.completed')],
  capabilityBoundary: {
    ...completedSnapshot.capabilityBoundary,
    answerProviderExecuted: true,
    citationValidationCompleted: true,
    numericValidationCompleted: true,
    temporalValidationCompleted: true,
    answerGenerated: true,
  },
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
      marketSeries: [],
      marketQuery: null,
      assumptions: [],
      answerGenerationAllowed: false,
    },
    error:
      status === 'FAILED'
        ? {
            code: 'agent_test_failure',
            message: summary,
            traceId: '4'.repeat(64),
          }
        : null,
    capabilityBoundary: {
      ...completedSnapshot.capabilityBoundary,
      typedToolRegistryExecuted: false,
      controlledRetrievalExecuted: false,
      documentArtifactInspected: false,
      localMarketSnapshotQueried: false,
      queryBundleNormalized: true,
      sqlMarketQueryExecuted: false,
      taskLineageAvailable: false,
      failedStepCheckpointReuse: false,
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
