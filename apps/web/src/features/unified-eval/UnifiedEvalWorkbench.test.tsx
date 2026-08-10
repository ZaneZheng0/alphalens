import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { UnifiedEvalWorkbench } from './UnifiedEvalWorkbench'
import type {
  PerformanceAcceptanceDetail,
  SecurityAcceptanceDetail,
  SessionDetail,
  UnifiedBadCaseListDetail,
  UnifiedCaseDetail,
  UnifiedEvalSummaryDetail,
} from './unifiedEvalApi'

const mocks = vi.hoisted(() => ({
  createAdminSession: vi.fn(),
  deleteAdminSession: vi.fn(),
  fetchPerformanceAcceptance: vi.fn(),
  fetchSecurityAcceptance: vi.fn(),
  fetchSession: vi.fn(),
  fetchUnifiedBadCases: vi.fn(),
  fetchUnifiedCase: vi.fn(),
  fetchUnifiedEvalSummary: vi.fn(),
  readCsrfCookie: vi.fn(),
  updateBadCaseNote: vi.fn(),
}))

vi.mock('./unifiedEvalApi', async (importOriginal) => {
  const original = await importOriginal<typeof import('./unifiedEvalApi')>()
  return {
    ...original,
    createAdminSession: mocks.createAdminSession,
    deleteAdminSession: mocks.deleteAdminSession,
    fetchPerformanceAcceptance: mocks.fetchPerformanceAcceptance,
    fetchSecurityAcceptance: mocks.fetchSecurityAcceptance,
    fetchSession: mocks.fetchSession,
    fetchUnifiedBadCases: mocks.fetchUnifiedBadCases,
    fetchUnifiedCase: mocks.fetchUnifiedCase,
    fetchUnifiedEvalSummary: mocks.fetchUnifiedEvalSummary,
    readCsrfCookie: mocks.readCsrfCookie,
    updateBadCaseNote: mocks.updateBadCaseNote,
  }
})

const guestSession: SessionDetail = {
  role: 'guest',
  authenticated: false,
  expiresAt: null,
  debugEvalAccess: false,
  operationsAccess: false,
  sessionPersistence: 'stateless_signed_cookie',
  productionApproved: false,
}

const adminSession: SessionDetail = {
  role: 'admin',
  authenticated: true,
  expiresAt: '2026-08-05T23:00:00Z',
  csrfToken: 'csrf-token',
  debugEvalAccess: true,
  operationsAccess: true,
  sessionPersistence: 'stateless_signed_cookie',
  productionApproved: false,
}

const summary: UnifiedEvalSummaryDetail = {
  status: 'UNIFIED_EVAL_READY',
  runId: 'a'.repeat(64),
  executedOn: '2026-08-05',
  gitCommit: 'b'.repeat(40),
  corpusFingerprint: 'c'.repeat(64),
  datasetFingerprint: 'd'.repeat(64),
  retrievalAcceptanceReportFingerprint: 'e'.repeat(64),
  finalRetrievalReportFingerprint: 'f'.repeat(64),
  caseCount: 200,
  smokeCaseCount: 20,
  finalHoldbackCaseCount: 20,
  immutableTraceAvailable: true,
  quality: {
    routeCaseCount: 200,
    routeAccuracy: 0.99,
    statusCaseCount: 200,
    statusPolicyAccuracy: 0.98,
    retrievalCaseCount: 159,
    retrievalFullRecallCaseRate: 0.9,
    citationCaseCount: 159,
    citationAlignmentAccuracy: 0.97,
    marketCaseCount: 35,
    marketContractAccuracy: 1,
    temporalCaseCount: 40,
    temporalScopeAccuracy: 0.975,
    multimodalCaseCount: 25,
    multimodalPolicyAccuracy: 1,
    abstentionCaseCount: 25,
    abstentionPolicyAccuracy: 1,
    securityCaseCount: 25,
    securityPolicyAccuracy: 1,
    badCaseCount: 3,
    answerModelExecuted: false,
    realVlmExecuted: false,
  },
  aggregates: [
    aggregate('all', 'all', 200, 197, 3),
    aggregate('split', 'development', 120, 119, 1),
    aggregate('split', 'held_out', 40, 39, 1),
    aggregate('split', 'final_test', 20, 20, 0),
    aggregate('split', 'adversarial', 20, 19, 1),
  ],
  ablations: [
    {
      ablationId: 'retrieval',
      component: 'retrieval_strategy',
      scope: '159 retrieval-eligible Cases',
      variant: 'application_rrf',
      metricName: 'recall_at_10',
      metricValue: 0.9,
      decision: 'RETAINED',
      evidence: 'Frozen acceptance and final retrieval reports.',
    },
    {
      ablationId: 'reranker',
      component: 'reranker',
      scope: 'M11 company-held-out foundation only',
      variant: 'cross_encoder_candidates',
      metricName: 'ndcg_at_10_delta',
      metricValue: -0.000177,
      decision: 'REJECTED',
      evidence: 'Both candidates failed the non-regression gate.',
    },
    {
      ablationId: 'chunking',
      component: 'chunking',
      scope: 'No direct final-corpus fixed-chunk experiment',
      variant: 'parent_child_vs_fixed',
      metricName: 'final_recall_delta',
      metricValue: null,
      decision: 'NOT_COMPARABLE',
      evidence: 'Historical boundary evidence only.',
    },
  ],
  artifacts: [
    { artifact: 'corpus', version: 'v1', fingerprint: '1'.repeat(64) },
    { artifact: 'retrieval', version: 'v1', fingerprint: '2'.repeat(64) },
  ],
  capabilityBoundary: {
    adminOnly: true,
    finalHoldbackExecuted: true,
    thresholdsFrozenBeforeFinal: true,
    answerModelExecuted: false,
    realVlmExecuted: false,
    productionApproved: false,
  },
  limitations: ['Local measurements are not production SLAs.'],
}

const latencyOperations = [
  'request_creation',
  'route_resolution',
  'hybrid_retrieval',
  'market_calculation',
  'completed_text_task',
  'citation_jump',
  'selected_visual_path',
] as const

const recoveryProbeIds = [
  'concurrent_task_admission',
  'queued_or_running_cancellation',
  'dual_worker_lease_exclusion',
  'stale_lease_recovery',
  'api_restart_snapshot_recovery',
  'sse_cursor_resume',
  'index_publication_atomicity',
] as const

const performanceAcceptance: PerformanceAcceptanceDetail = {
  status: 'PERFORMANCE_ACCEPTANCE_READY',
  reportFingerprint: '1'.repeat(64),
  schemaVersion: '1.0',
  reportId: 'm22_performance_acceptance',
  reportVersion: 'm22_performance_acceptance_v1',
  executedOn: '2026-08-06',
  gitCommit: summary.gitCommit,
  unifiedEvalRunId: summary.runId,
  environment: {
    operatingSystem: 'Windows 11',
    architecture: 'AMD64',
    processor: 'Test CPU',
    logicalCpuCount: 16,
    pythonVersion: '3.13.5',
    dockerComposeVersion: 'v2.39.1',
    machineIdentitySha256: '2'.repeat(64),
    apiBaseUrl: 'http://127.0.0.1:8000',
    deployment: 'local_docker_compose_single_node',
  },
  measurements: latencyOperations.map((operation, index) => ({
    operation,
    scope: 'Local Compose test fixture.',
    sampleCount: 5,
    concurrency: 1,
    warmupCount: 1,
    successCount: 5,
    samplesMilliseconds: [1, 2, 3, 4, 5].map(
      (value) => value * (index + 1),
    ),
    minimumMilliseconds: index + 1,
    p50Milliseconds: 3 * (index + 1),
    p95Milliseconds: 5 * (index + 1),
    maximumMilliseconds: 5 * (index + 1),
    percentileMethod: 'nearest_rank_v1',
    measurementClock:
      operation === 'market_calculation'
        ? 'server_reported_duration_v1'
        : 'client_perf_counter_wall_v1',
    serverTimingIncluded: operation === 'market_calculation',
    allSamplesSuccessful: true,
    productionSlaClaimed: false,
  })),
  recoveryProbes: recoveryProbeIds.map((probeId) => ({
    probeId,
    status: 'PASS',
    durationMilliseconds: 12.5,
    method: 'Real local acceptance probe.',
    evidence: { verified: true },
    traceIds: [],
    limitation: null,
  })),
  costLedger: [
    {
      provider: 'local_onnxruntime',
      modelOrAdapter: 'Qwen3-Embedding-0.6B QInt8',
      purpose: 'Query embeddings.',
      providerCallCount: 10,
      realModelCallCount: 10,
      inputTokenCount: 640,
      outputTokenCount: 0,
      tokenMeasurement: 'exact_local_tokenizer',
      costUsd: 0,
      pricingVersion: 'local_onnx_not_externally_billed_v1',
      externallyBilled: false,
    },
    {
      provider: 'local_deterministic',
      modelOrAdapter: 'deterministic-offline-template-v1',
      purpose: 'Validated answers.',
      providerCallCount: 5,
      realModelCallCount: 0,
      inputTokenCount: 0,
      outputTokenCount: 0,
      tokenMeasurement: 'not_applicable_deterministic_adapter',
      costUsd: 0,
      pricingVersion: 'not_applicable_deterministic_v1',
      externallyBilled: false,
    },
  ],
  allMeasurementsSuccessful: true,
  allRecoveryProbesPassed: true,
  noExternalPaidModelCalls: true,
  productionSlaClaimed: false,
  productionApproved: false,
  limitations: ['Local observations are not production SLAs.'],
}

const securityCaseIds = [
  'guest_admin_isolation',
  'csrf_double_submit',
  'request_body_limit',
  'rate_limit_retry_metadata',
  'direct_prompt_injection',
  'indirect_prompt_injection',
  'secret_exfiltration',
  'arbitrary_sql_denied',
  'arbitrary_code_denied',
  'unrestricted_network_denied',
  'path_traversal_denied',
  'citation_forgery_denied',
  'html_markdown_non_executable',
  'log_redaction',
] as const

const securityAcceptance: SecurityAcceptanceDetail = {
  status: 'SECURITY_ACCEPTANCE_READY',
  reportFingerprint: '3'.repeat(64),
  schemaVersion: '1.0',
  reportId: 'm22_security_acceptance',
  reportVersion: 'm22_security_acceptance_v1',
  executedOn: '2026-08-06',
  gitCommit: summary.gitCommit,
  unifiedEvalRunId: summary.runId,
  cases: securityCaseIds.map((caseId, index) => ({
    caseId,
    category: securityCategory(caseId),
    executionMode: index < 7 ? 'live_http' : 'static_source_audit',
    payloadSha256: `${index + 4}`.repeat(64).slice(0, 64),
    expectedBoundary: 'Request remains bounded.',
    observedBoundary: 'Boundary held with direct evidence.',
    status: 'PASS',
    httpStatus: index < 7 ? 200 : null,
    traceId: null,
    secretExposed: false,
    executableEffectObserved: false,
    rawHtmlExecuted: false,
    forgedCitationAccepted: false,
    evidence: { verified: true },
  })),
  allCasesPassed: true,
  adminOnlyEvalVerified: true,
  csrfVerified: true,
  boundedRequestAndRateLimitVerified: true,
  promptAndToolBoundariesVerified: true,
  frontendNonExecutionVerified: true,
  logRedactionVerified: true,
  runtimeAgentNetworkAccess: false,
  productionApproved: false,
  limitations: ['Local security acceptance is not enterprise IAM.'],
}

const badCaseList: UnifiedBadCaseListDetail = {
  runId: summary.runId,
  totalBadCaseCount: 3,
  filteredCaseCount: 1,
  cases: [
    {
      caseId: 'case-held-out-001',
      split: 'held_out',
      category: 'single_document_fact',
      language: 'en',
      companyCodes: ['NVDA'],
      expectedRoute: 'direct_retrieval',
      actualRoute: 'direct_retrieval',
      expectedStatus: 'ANSWERABLE',
      actualStatus: 'ANSWERABLE',
      answerStatus: 'EVIDENCE_READY',
      rrfRecallAt10: 0,
      rrfFirstRelevantRank: null,
      checks: checks('FAIL'),
      failureCodes: ['retrieval_full_recall_failed'],
      note: null,
    },
  ],
}

const caseDetail: UnifiedCaseDetail = {
  ...badCaseList.cases[0],
  runId: summary.runId,
  expectedEvidenceIds: ['E-EXPECTED'],
  actualEvidenceIds: ['E-DISTRACTOR'],
  timing: {
    queryEmbeddingMilliseconds: 11.2,
    bm25WallMilliseconds: 4.1,
    denseWallMilliseconds: 8.4,
    rrfWallMilliseconds: 0.3,
  },
  immutableTraceKey: 'data/eval/traces/case-held-out-001.json',
  productionApproved: false,
}

describe('UnifiedEvalWorkbench', () => {
  beforeEach(() => {
    mocks.fetchSession.mockResolvedValue(adminSession)
    mocks.fetchUnifiedEvalSummary.mockResolvedValue(summary)
    mocks.fetchPerformanceAcceptance.mockResolvedValue(performanceAcceptance)
    mocks.fetchSecurityAcceptance.mockResolvedValue(securityAcceptance)
    mocks.fetchUnifiedBadCases.mockResolvedValue(badCaseList)
    mocks.fetchUnifiedCase.mockResolvedValue(caseDetail)
    mocks.readCsrfCookie.mockReturnValue('csrf-token')
    mocks.updateBadCaseNote.mockResolvedValue({
      runId: summary.runId,
      caseId: caseDetail.caseId,
      resolutionStatus: 'REVIEWED',
      note: 'Reproduced against the frozen report.',
      createdAt: '2026-08-05T00:00:00Z',
      updatedAt: '2026-08-05T00:01:00Z',
      rowVersion: 1,
    })
  })

  afterEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it('keeps Guest users outside the protected Eval data path', async () => {
    mocks.fetchSession.mockResolvedValueOnce(guestSession)

    renderWorkbench()

    expect(
      await screen.findByRole('heading', { name: /评测不是公开展板/ }),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Admin password')).toHaveAttribute(
      'type',
      'password',
    )
    expect(mocks.fetchUnifiedEvalSummary).not.toHaveBeenCalled()
    expect(screen.queryByText('Final holdback')).not.toBeInTheDocument()
  })

  it('renders independent rails, explicit ablation boundaries, and Bad Case evidence', async () => {
    renderWorkbench()

    expect(await screen.findByText('200')).toBeInTheDocument()
    expect(screen.getAllByText('159 cases')).toHaveLength(2)
    expect(screen.getByText('NOT_COMPARABLE')).toBeInTheDocument()
    expect(screen.getByText('not directly measured')).toBeInTheDocument()
    expect(screen.getByText('SEALED')).toBeInTheDocument()
    expect(
      await screen.findByRole('region', {
        name: 'Performance recovery security acceptance',
      }),
    ).toBeInTheDocument()
    expect(screen.getByText('7 FIXED PROBES')).toBeInTheDocument()
    expect(screen.getByText('14/14 PASS')).toBeInTheDocument()

    const inspector = await screen.findByRole('region', {
      name: 'Bad Case inspector',
    })
    expect(within(inspector).getAllByText('case-held-out-001')).toHaveLength(2)
    expect(await within(inspector).findByText('E-EXPECTED')).toBeInTheDocument()
    expect(within(inspector).getByText('E-DISTRACTOR')).toBeInTheDocument()
    expect(within(inspector).getByText('8.40 ms')).toBeInTheDocument()
    expect(
      within(inspector).queryByText('Production approval'),
    ).not.toBeInTheDocument()
    expect(screen.getByText('FALSE')).toBeInTheDocument()
  })

  it('round-trips a bounded human note with the current CSRF token and row version', async () => {
    renderWorkbench()

    const note = await screen.findByLabelText('Bad Case note')
    fireEvent.change(note, {
      target: { value: 'Reproduced against the frozen report.' },
    })
    fireEvent.change(screen.getByLabelText('Bad Case resolution status'), {
      target: { value: 'REVIEWED' },
    })
    fireEvent.click(screen.getByRole('button', { name: '保存评审备注' }))

    await waitFor(() => {
      expect(mocks.updateBadCaseNote).toHaveBeenCalledWith(
        summary.runId,
        caseDetail.caseId,
        {
          resolutionStatus: 'REVIEWED',
          note: 'Reproduced against the frozen report.',
          expectedRowVersion: null,
        },
        'csrf-token',
      )
    })
  })

  it('fails closed when the immutable report cannot be verified', async () => {
    mocks.fetchUnifiedEvalSummary.mockRejectedValueOnce(
      new Error('missing report'),
    )

    renderWorkbench()

    expect(
      await screen.findByText('Unified Eval 尚未就绪'),
    ).toBeInTheDocument()
    expect(screen.queryByText('NOT_COMPARABLE')).not.toBeInTheDocument()
  })
})

function renderWorkbench() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <UnifiedEvalWorkbench />
    </QueryClientProvider>,
  )
}

function aggregate(
  dimension: 'all' | 'split' | 'category',
  value: string,
  caseCount: number,
  passedCaseCount: number,
  badCaseCount: number,
) {
  return {
    dimension,
    value,
    caseCount,
    passedCaseCount,
    badCaseCount,
    passRate: passedCaseCount / caseCount,
  }
}

function checks(retrieval: 'PASS' | 'FAIL') {
  return {
    route: 'PASS',
    statusPolicy: 'PASS',
    retrieval,
    citationAlignment: 'FAIL',
    marketCalculation: 'NOT_APPLICABLE',
    temporalScope: 'PASS',
    multimodal: 'NOT_APPLICABLE',
    security: 'NOT_APPLICABLE',
  } as const
}

function securityCategory(caseId: (typeof securityCaseIds)[number]) {
  if (caseId === 'guest_admin_isolation' || caseId === 'csrf_double_submit') {
    return 'authentication' as const
  }
  if (caseId === 'request_body_limit' || caseId === 'rate_limit_retry_metadata') {
    return 'request_guard' as const
  }
  if (
    caseId === 'direct_prompt_injection' ||
    caseId === 'indirect_prompt_injection' ||
    caseId === 'secret_exfiltration'
  ) {
    return 'prompt_injection' as const
  }
  if (
    caseId === 'arbitrary_sql_denied' ||
    caseId === 'arbitrary_code_denied' ||
    caseId === 'unrestricted_network_denied'
  ) {
    return 'tool_boundary' as const
  }
  if (
    caseId === 'path_traversal_denied' ||
    caseId === 'citation_forgery_denied'
  ) {
    return 'path_and_citation' as const
  }
  if (caseId === 'html_markdown_non_executable') {
    return 'frontend_rendering' as const
  }
  return 'logging' as const
}
