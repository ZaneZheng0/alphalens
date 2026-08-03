import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import {
  ControlledRetrievalWorkbench,
} from './ControlledRetrievalWorkbench'
import type { ControlledRetrievalResponse } from './researchApi'

const result: ControlledRetrievalResponse['lanes'][number]['results'][number] = {
  rank: 1,
  score: 0.032522,
  chunkId: `chunk_${'1'.repeat(32)}`,
  parentChunkId: `parent_${'a'.repeat(32)}`,
  documentId: 'document_apple_2024_10k',
  companyCode: 'AAPL',
  documentType: '10-K',
  publishedDate: '2024-11-01',
  pageNumber: 22,
  sectionPath: ['PART II', 'Buybacks'],
  contentHash: '1'.repeat(64),
  contentExcerpt:
    'The Board authorized up to $110 billion for repurchases.',
  sourceSpans: [
    {
      blockId: 'block_document_apple_2024_10k_p0022_b0027',
      pageIndex: 21,
      pageNumber: 22,
      startChar: 0,
      endChar: 60,
      bbox: {
        x0: 0.1,
        y0: 0.2,
        x1: 0.9,
        y1: 0.3,
      },
      overlapFromPrevious: false,
    },
  ],
  contributions: [
    {
      source: 'bm25',
      sourceRank: 1,
      sourceScore: 10,
      weight: 1,
      contribution: 0.016393,
    },
    {
      source: 'dense',
      sourceRank: 1,
      sourceScore: 0.8,
      weight: 1,
      contribution: 0.016393,
    },
  ],
}

const completedResponse: ControlledRetrievalResponse = {
  status: 'ONLINE_RETRIEVAL_COMPLETED',
  traceId: '2'.repeat(64),
  configVersion: 'controlled-online-retrieval-v1',
  configFingerprint: '3'.repeat(64),
  temporalConfigVersion: 'temporal-as-of-resolution-v1',
  temporalConfigFingerprint:
    '270a792b8865c6206e7aec820c69415a0736f5d24c71eb111d5646f437098b9a',
  indexAlias: 'alphalens_filings_foundation_current',
  query: {
    executionStatus: 'EXECUTE',
    rawQuery:
      'What repurchase authorization did Apple disclose?',
    normalizedQuery:
      'What repurchase authorization did Apple disclose?',
    language: 'en',
    route: 'text_rag',
    companyCode: 'AAPL',
    detectedCompanyCodes: ['AAPL'],
    documentTypes: [],
    eventType: 'share_repurchase',
    temporal: {
      asOf: null,
      publishedFrom: null,
      publishedTo: null,
      reportYear: null,
      latestOnly: false,
      dateMentions: [],
      sortConstraint: 'relevance',
    },
    reasonCodes: ['ROUTE_TEXT_RAG', 'SINGLE_COMPANY_RESOLVED'],
    userMessage: '查询已通过受控路由, 可执行在线混合检索。',
  },
  filters: {
    companyCodes: ['AAPL'],
    documentIds: ['document_apple_2024_10k'],
    documentTypes: [],
    publishedFrom: null,
    publishedTo: null,
    asOf: null,
    latestDocumentOnly: false,
    hardFilterApplied: true,
  },
  temporalResolution: null,
  runtime: {
    candidateId: 'qwen3-embedding-0.6b',
    runtimeFingerprint:
      'cc00e3edc93849cde26ca89cab39dea0166b1ef1a18eafdb28cb79d4ad501d67',
    queryTokenCount: 12,
    modelLoadedInApi: true,
    rerankerDecision: 'NO_RERANKER_PASSED',
    rerankerFallback: 'rrf',
  },
  lanes: [
    {
      strategy: 'bm25',
      topK: 30,
      engineMilliseconds: 2,
      wallMilliseconds: 4.1,
      results: [{ ...result, contributions: [] }],
    },
    {
      strategy: 'dense',
      topK: 30,
      engineMilliseconds: 3,
      wallMilliseconds: 7.2,
      results: [{ ...result, score: 0.8, contributions: [] }],
    },
    {
      strategy: 'rrf',
      topK: 30,
      wallMilliseconds: 0.2,
      results: [result],
    },
  ],
  contextPack: {
    schemaVersion: '1.0',
    fingerprint: '4'.repeat(64),
    query: 'What repurchase authorization did Apple disclose?',
    route: 'text_rag',
    companyCode: 'AAPL',
    coverage: [
      {
        requirement: 'query_evidence',
        status: 'COVERED',
        evidenceIds: ['E1'],
        note: 'At least one validated Child is available.',
      },
    ],
    evidenceGroups: [
      {
        groupId: 'G1',
        parentChunkId: result.parentChunkId,
        documentId: result.documentId,
        companyCode: 'AAPL',
        title: 'Apple Inc. 2024 Form 10-K',
        documentType: '10-K',
        reportPeriod: '2024-FY',
        publishedDate: '2024-11-01',
        sectionPath: ['PART II', 'Buybacks'],
        pageStart: 22,
        pageEnd: 22,
        contextMode: 'parent_full',
        contextText:
          'The Board authorized up to $110 billion for repurchases.',
        contextUnits: 120,
        neighborChildIds: [],
        evidence: [
          {
            evidenceId: 'E1',
            retrievalRank: 1,
            retrievalScore: 0.032522,
            chunkId: result.chunkId,
            parentChunkId: result.parentChunkId,
            documentId: result.documentId,
            companyCode: 'AAPL',
            title: 'Apple Inc. 2024 Form 10-K',
            documentType: '10-K',
            reportPeriod: '2024-FY',
            publishedDate: '2024-11-01',
            pageNumber: 22,
            sectionPath: ['PART II', 'Buybacks'],
            quote:
              'The Board authorized up to $110 billion for repurchases.',
            sourceSpans: result.sourceSpans,
          },
        ],
      },
    ],
    assumptions: [
      'Context units are not exact model tokens.',
      'Reranking is disabled.',
    ],
    allowedCitationIds: ['E1'],
    budget: {
      unitName: 'unicode-budget',
      unitVersion: '1.0',
      maximumUnits: 9000,
      usedUnits: 120,
      remainingUnits: 8880,
      exactModelTokens: false,
    },
    rerankerApplied: false,
    temporalRelationResolutionApplied: false,
    answerGenerationAllowed: false,
  },
  timing: {
    routerMilliseconds: 0.2,
    corpusMilliseconds: 1.1,
    temporalResolutionMilliseconds: 0,
    queryEmbeddingMilliseconds: 28.4,
    bm25WallMilliseconds: 4.1,
    bm25EngineMilliseconds: 2,
    denseWallMilliseconds: 7.2,
    denseEngineMilliseconds: 3,
    fusionMilliseconds: 0.2,
    contextCompilerMilliseconds: 0.5,
    totalMilliseconds: 42.4,
  },
  trace: [
    {
      sequence: 1,
      code: 'QUERY_ROUTED',
      label: 'Deterministic Query Router',
      detail: 'text_rag',
      status: 'COMPLETED',
    },
    {
      sequence: 2,
      code: 'HARD_FILTERS_RESOLVED',
      label: 'Metadata filters',
      detail: '1 immutable filing',
      status: 'COMPLETED',
    },
    {
      sequence: 3,
      code: 'QUERY_EMBEDDED',
      label: 'Selected Qwen embedding',
      detail: '12 tokens',
      status: 'COMPLETED',
    },
    {
      sequence: 4,
      code: 'HYBRID_RETRIEVAL_EXECUTED',
      label: 'BM25 + Dense + RRF',
      detail: 'same filters',
      status: 'COMPLETED',
    },
    {
      sequence: 5,
      code: 'RERANKER_SKIPPED',
      label: 'M11 decision',
      detail: 'No reranker passed',
      status: 'SKIPPED',
    },
    {
      sequence: 6,
      code: 'CONTEXT_PACK_COMPILED',
      label: 'Parent/neighbor Context Compiler',
      detail: 'E1',
      status: 'COMPLETED',
    },
  ],
  capabilityBoundary: {
    controlledOnlineQueryAvailable: true,
    liveQueryExecuted: true,
    queryRouterExecuted: true,
    selectedEmbeddingLoaded: true,
    bm25Executed: true,
    denseExecuted: true,
    rrfExecuted: true,
    rerankerExecuted: false,
    contextPackCompiled: true,
    temporalRelationResolutionExecuted: false,
    agentToolsExecuted: false,
    multimodalModelExecuted: false,
    answerGenerated: false,
    productionApproved: false,
    retrievalQualityClaimable: false,
  },
  limitations: ['Two-company controlled corpus.'],
}

const clarificationResponse: ControlledRetrievalResponse = {
  ...completedResponse,
  status: 'CLARIFICATION_REQUIRED',
  query: {
    ...completedResponse.query,
    executionStatus: 'CLARIFICATION_REQUIRED',
    companyCode: null,
    detectedCompanyCodes: [],
    reasonCodes: ['COMPANY_REQUIRED'],
    userMessage: '请明确研究 AAPL/Apple 或 NVDA/NVIDIA。',
  },
  filters: {
    ...completedResponse.filters,
    companyCodes: [],
    documentIds: [],
    hardFilterApplied: false,
  },
  runtime: {
    ...completedResponse.runtime,
    candidateId: null,
    runtimeFingerprint: null,
    queryTokenCount: null,
    modelLoadedInApi: false,
  },
  lanes: [],
  contextPack: null,
  timing: {
    ...completedResponse.timing,
    queryEmbeddingMilliseconds: 0,
    bm25WallMilliseconds: 0,
    bm25EngineMilliseconds: undefined,
    denseWallMilliseconds: 0,
    denseEngineMilliseconds: undefined,
    fusionMilliseconds: 0,
    contextCompilerMilliseconds: 0,
    totalMilliseconds: 0.3,
  },
  trace: [
    {
      sequence: 1,
      code: 'QUERY_ROUTED',
      label: 'Deterministic Query Router',
      detail: 'COMPANY_REQUIRED',
      status: 'COMPLETED',
    },
    {
      sequence: 2,
      code: 'EXECUTION_STOPPED',
      label: 'Controlled boundary',
      detail: 'company required',
      status: 'STOPPED',
    },
  ],
  capabilityBoundary: {
    ...completedResponse.capabilityBoundary,
    liveQueryExecuted: false,
    selectedEmbeddingLoaded: false,
    bm25Executed: false,
    denseExecuted: false,
    rrfExecuted: false,
    contextPackCompiled: false,
  },
}

const temporalResponse: ControlledRetrievalResponse = {
  ...completedResponse,
  query: {
    ...completedResponse.query,
    rawQuery:
      '截至 2025-05-02，Apple 披露的股票回购计划利用进度是什么？',
    normalizedQuery:
      '截至 2025-05-02，Apple 披露的股票回购计划利用进度是什么？',
    route: 'temporal_rag',
    temporal: {
      asOf: '2025-05-02',
      publishedFrom: null,
      publishedTo: '2025-05-02',
      reportYear: 2025,
      latestOnly: false,
      dateMentions: ['2025-05-02'],
      sortConstraint: 'relevance',
    },
    reasonCodes: [
      'ROUTE_TEMPORAL_RAG',
      'SINGLE_COMPANY_RESOLVED',
      'AS_OF_HARD_FILTER',
    ],
  },
  filters: {
    ...completedResponse.filters,
    documentIds: [
      'document_apple_2025_q2_10q',
      'document_apple_2025_q1_10q',
    ],
    publishedTo: '2025-05-02',
    asOf: '2025-05-02',
  },
  temporalResolution: {
    schemaVersion: '1.0',
    fingerprint: '5'.repeat(64),
    configVersion: 'temporal-as-of-resolution-v1',
    configFingerprint:
      '270a792b8865c6206e7aec820c69415a0736f5d24c71eb111d5646f437098b9a',
    mode: 'PROGRESSION_COMPARE',
    companyCode: 'AAPL',
    eventId: 'event_aapl_share_repurchase_progression',
    eventStatus: 'IN_PROGRESS',
    requestedAsOf: '2025-05-02',
    effectiveAsOf: '2025-05-02',
    asOfSource: 'EXPLICIT_AS_OF',
    availableDocumentIds: [
      'document_apple_2023_10k',
      'document_apple_2024_10k',
      'document_apple_2025_q1_10q',
      'document_apple_2025_q2_10q',
    ],
    eligibleDocumentIds: [
      'document_apple_2023_10k',
      'document_apple_2024_10k',
      'document_apple_2025_q1_10q',
      'document_apple_2025_q2_10q',
    ],
    excludedFutureDocumentIds: [
      'document_apple_2025_q3_10q',
      'document_apple_2025_10k',
    ],
    currentDocumentId: 'document_apple_2025_q2_10q',
    priorDocumentId: 'document_apple_2025_q1_10q',
    retrievalDocumentIds: [
      'document_apple_2025_q2_10q',
      'document_apple_2025_q1_10q',
    ],
    documentStates: [
      {
        documentId: 'document_apple_2023_10k',
        documentType: '10-K',
        reportPeriod: '2023-FY',
        publishedDate: '2023-11-03',
        availability: 'AVAILABLE',
        role: 'HISTORICAL',
        eligibleForQuery: true,
        selectedForRetrieval: false,
      },
      {
        documentId: 'document_apple_2024_10k',
        documentType: '10-K',
        reportPeriod: '2024-FY',
        publishedDate: '2024-11-01',
        availability: 'AVAILABLE',
        role: 'HISTORICAL',
        eligibleForQuery: true,
        selectedForRetrieval: false,
      },
      {
        documentId: 'document_apple_2025_q1_10q',
        documentType: '10-Q',
        reportPeriod: '2025-Q1',
        publishedDate: '2025-01-31',
        availability: 'AVAILABLE',
        role: 'PRIOR',
        eligibleForQuery: true,
        selectedForRetrieval: true,
      },
      {
        documentId: 'document_apple_2025_q2_10q',
        documentType: '10-Q',
        reportPeriod: '2025-Q2',
        publishedDate: '2025-05-02',
        availability: 'AVAILABLE',
        role: 'CURRENT',
        eligibleForQuery: true,
        selectedForRetrieval: true,
      },
      {
        documentId: 'document_apple_2025_q3_10q',
        documentType: '10-Q',
        reportPeriod: '2025-Q3',
        publishedDate: '2025-08-01',
        availability: 'NOT_YET_AVAILABLE',
        role: 'FUTURE',
        eligibleForQuery: false,
        selectedForRetrieval: false,
      },
      {
        documentId: 'document_apple_2025_10k',
        documentType: '10-K',
        reportPeriod: '2025-FY',
        publishedDate: '2025-10-31',
        availability: 'NOT_YET_AVAILABLE',
        role: 'FUTURE',
        eligibleForQuery: false,
        selectedForRetrieval: false,
      },
    ],
    progressionEdges: [
      {
        relationId: 'relation_aapl_2025_q2_progresses_2025_q1',
        relationType: 'PROGRESSES',
        sourceDocumentId: 'document_apple_2025_q2_10q',
        targetDocumentId: 'document_apple_2025_q1_10q',
        sourcePublishedDate: '2025-05-02',
        targetPublishedDate: '2025-01-31',
        effectiveAt: '2025-05-02T00:00:00Z',
        evidenceBlockId:
          'block_document_apple_2025_q2_10q_p0025_b0023',
        evidencePageNumber: 25,
        evidenceChunkIds: [`chunk_${'6'.repeat(32)}`],
        rationale:
          'The later filing reports a later state of the same program.',
      },
    ],
    relationTypesApplied: ['PROGRESSES'],
    correctionResolutionApplied: false,
    supersessionResolutionApplied: false,
    cancellationResolutionApplied: false,
    conflictResolutionApplied: false,
    assumptions: [
      'Only filings published on or before the cutoff are available.',
      'PROGRESSES is not legal supersession.',
    ],
  },
  contextPack: {
    ...completedResponse.contextPack,
    route: 'temporal_rag',
    assumptions: [
      'Context units are not exact model tokens.',
      'PROGRESSES is not legal supersession.',
    ],
    temporalRelationResolutionApplied: true,
  },
  timing: {
    ...completedResponse.timing,
    temporalResolutionMilliseconds: 0.4,
  },
  trace: [
    completedResponse.trace[0],
    {
      sequence: 2,
      code: 'TEMPORAL_AS_OF_RESOLVED',
      label: 'Temporal / As-Of resolver',
      detail: 'PROGRESSION_COMPARE',
      status: 'COMPLETED',
    },
    ...completedResponse.trace.slice(1).map((step) => ({
      ...step,
      sequence: step.sequence + 1,
    })),
  ],
  capabilityBoundary: {
    ...completedResponse.capabilityBoundary,
    temporalRelationResolutionExecuted: true,
  },
}

function renderWorkbench() {
  const client = new QueryClient({
    defaultOptions: {
      mutations: { retry: false },
      queries: { retry: false },
    },
  })
  return render(
    <QueryClientProvider client={client}>
      <ControlledRetrievalWorkbench />
    </QueryClientProvider>,
  )
}

function jsonResponse(payload: object) {
  return new Response(JSON.stringify(payload), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it('renders real online lanes, RRF provenance, and ContextPack', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() => Promise.resolve(jsonResponse(completedResponse))),
  )
  renderWorkbench()

  const input = screen.getByLabelText('在线研究问题')
  const form = input.closest('form')
  expect(form).not.toBeNull()
  fireEvent.submit(form)

  const resultRegion = await screen.findByRole('region', {
    name: 'Controlled online retrieval result',
  })
  expect(
    within(resultRegion).getByText('ONLINE_RETRIEVAL_COMPLETED'),
  ).toBeInTheDocument()
  expect(
    within(resultRegion).getByLabelText('Online RRF contributions'),
  ).toBeInTheDocument()
  expect(
    within(resultRegion).getByRole('region', {
      name: 'Online Context Inspector',
    }),
  ).toBeInTheDocument()
  expect(within(resultRegion).getByText(/parent_full/)).toBeInTheDocument()
  expect(within(resultRegion).getByText('E1')).toBeInTheDocument()
  expect(
    within(resultRegion).getByText('reranker: false'),
  ).toBeInTheDocument()
})

it('shows clarification without claiming embedding or retrieval', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() => Promise.resolve(jsonResponse(clarificationResponse))),
  )
  renderWorkbench()

  fireEvent.click(screen.getByRole('button', { name: 'Clarification' }))
  const form = screen.getByLabelText('在线研究问题').closest('form')
  expect(form).not.toBeNull()
  fireEvent.submit(form)

  expect(
    await screen.findByText('CLARIFICATION_REQUIRED'),
  ).toBeInTheDocument()
  expect(
    screen.getByText('No embedding or search was executed.'),
  ).toBeInTheDocument()
  expect(screen.getByText('Qwen loaded: false')).toBeInTheDocument()
  expect(
    screen.queryByLabelText('Online Context Inspector'),
  ).not.toBeInTheDocument()
})

it('renders the As-Of timeline and evidence-backed progression path', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() => Promise.resolve(jsonResponse(temporalResponse))),
  )
  renderWorkbench()

  fireEvent.click(screen.getByRole('button', { name: 'Apple · As-Of' }))
  const form = screen.getByLabelText('在线研究问题').closest('form')
  expect(form).not.toBeNull()
  fireEvent.submit(form)

  const inspector = await screen.findByRole('region', {
    name: 'Temporal As-Of Inspector',
  })
  expect(
    within(inspector).getByText(/PROGRESSION_COMPARE/),
  ).toBeInTheDocument()
  expect(
    within(inspector).getAllByText('document_apple_2025_q2_10q'),
  ).toHaveLength(2)
  expect(
    within(inspector).getByText('2 future excluded'),
  ).toBeInTheDocument()
  expect(
    within(inspector).getByText(
      'block_document_apple_2025_q2_10q_p0025_b0023',
    ),
  ).toBeInTheDocument()
  expect(
    within(inspector).getByText('PROGRESSES ≠ SUPERSEDED'),
  ).toBeInTheDocument()
})
