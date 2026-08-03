import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from './App'
import { queryClient } from './app/queryClient'
import {
  SUPPORTED_RESEARCH_QUERY,
  type ResearchTaskSnapshot,
} from './features/research/researchApi'
import { useResearchWorkspaceStore } from './features/research/researchStore'

const citation = {
  citationId: 'citation_apple_2024_10k_p22',
  claimId: 'claim_buyback_authorization',
  evidenceId: 'E1',
  documentId: 'document_apple_2024_10k',
  blockId: 'block_document_apple_2024_10k_p0022_b0027',
  pageNumber: 22,
  pageLabel: '19',
  quote:
    'the Company was authorized by the Board to purchase up to $110 billion of the Company’s common stock',
}

const documentParse = {
  documentId: 'document_apple_2024_10k',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  sourceAvailable: true,
  artifactAvailable: true,
  status: 'PARSED',
  parser: {
    name: 'PyMuPDF',
    version: '1.28.0',
    configVersion: 'pymupdf-v1',
    fingerprint:
      'e2898aa120915dfc70605018c2a1f2312ea5a3bfc5ba81e398b06169de57c4e5',
  },
  coordinateSystem: 'normalized_top_left',
  documentIrHash:
    'sha256:27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d',
  pageCount: 121,
  textBlockCount: 2139,
  imageBlockCount: 0,
  lowTextPageCount: 0,
  failedPageCount: 0,
  invalidBboxCount: 0,
  parseQuality: 1,
  semanticAccuracyEvaluated: false,
} as const

const documentChunks = {
  documentId: 'document_apple_2024_10k',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  sourceAvailable: true,
  parseAvailable: true,
  artifactAvailable: true,
  status: 'CHUNKED',
  chunking: {
    configVersion: 'parent-child-v1',
    fingerprint:
      '31e07fd44cc95818b6d90100b3a3a89e20cfbe42f0824de647aa649758a7d7e8',
    strategy: 'structure_aware_parent_child',
    tokenizerName: 'unicode-budget',
    tokenizerVersion: '1.0',
    exactModelTokens: false,
    contextPrefixVersion: 'v1',
  },
  documentIrHash:
    'sha256:27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d',
  chunkSetHash:
    'sha256:bfc5b1219385a701b87dea23fe32328e3e2d4988d869eeba91d1f7268f73511c',
  sourceTextBlockCount: 2139,
  includedTextBlockCount: 2082,
  excludedBoilerplateBlockCount: 57,
  parentCount: 238,
  childCount: 394,
  maximumChildUnits: 698,
  maximumContextualizedChildUnits: 751,
  forcedOverlapChildCount: 0,
  representedSourceCharacterRatio: 1,
} as const

const documentIndex = {
  documentId: 'document_apple_2024_10k',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  sourceAvailable: true,
  parseAvailable: true,
  chunkAvailable: true,
  embeddingAvailable: true,
  engineAvailable: true,
  indexAvailable: true,
  status: 'INDEXED',
  candidateGate: {
    registryVersion: 'embedding-candidates-v1',
    fingerprint:
      '751b9b855746b4e3fe69b61365906875c0e98be088fddf562a5be5ea8db4ee10',
    selectionStatus: 'PENDING_HARD_NEGATIVE_EVAL',
    selectedCandidateId: null,
    goldDatasetAvailable: true,
    goldDatasetStatus: 'FOUNDATION_DEVELOPMENT_ONLY',
    goldDatasetId: 'finance-hard-negative-foundation',
    goldDatasetVersion: 'finance-hard-negative-foundation-v1',
    goldDatasetFingerprint:
      '66bf9b2dbb1a69ca3790501ecfe38dc72c12e4db3471d693e52ab654c8d335e0',
    selectionEligible: false,
    productionCandidateEvaluationCompleted: false,
    candidateModelIds: ['BAAI/bge-m3', 'Qwen/Qwen3-Embedding-0.6B'],
  },
  embedding: {
    configVersion: 'deterministic-fixture-v1',
    fingerprint:
      '902266753f4d3e354fe16631125ba01849ff0a9cd566cbe05ef4806c6d4ef2c1',
    provider: 'deterministic_fixture',
    modelId: 'alphalens/deterministic-fixture-embedding',
    modelRevision: 'sha256-counter-v1',
    dimensions: 1024,
    distanceMetric: 'cosine',
    normalized: true,
    inputField: 'contextualized_content',
    productionModel: false,
    semanticQualityEvaluated: false,
  },
  indexing: {
    configVersion: 'elasticsearch-v1',
    fingerprint:
      'ece4d864403f95eb3a5561c0a70c9546d49b1a714be8f067a662bd6dc14ad5ae',
    engine: 'elasticsearch',
    supportedServerMajor: 8,
    requiredPlugins: ['analysis-smartcn'],
    indexSchemaVersion: 'v001',
    aliasName: 'alphalens_documents_current',
    textAnalyzer: 'smartcn',
    denseVectorDimensions: 1024,
    denseVectorSimilarity: 'cosine',
    hnsw: true,
    retrievalQualityEvaluated: false,
  },
  documentIrHash:
    'sha256:27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d',
  chunkSetHash:
    'sha256:bfc5b1219385a701b87dea23fe32328e3e2d4988d869eeba91d1f7268f73511c',
  embeddingSetHash:
    'sha256:1111111111111111111111111111111111111111111111111111111111111111',
  indexIdentity:
    '2222222222222222222222222222222222222222222222222222222222222222',
  indexName: 'alphalens_documents_v001_222222222222',
  engineVersion: '8.19.0',
  expectedChildCount: 394,
  indexedDocumentCount: 394,
  pluginVerified: true,
  mappingMetaVerified: true,
  documentCountVerified: true,
  completeChunkIdSetVerified: true,
  exactIdSmokeVerified: true,
  aliasTargetVerified: true,
  productionModel: false,
  semanticQualityEvaluated: false,
  retrievalPerformed: false,
  retrievalQualityEvaluated: false,
} as const

const retrievalEvalFoundation = {
  status: 'FOUNDATION_READY',
  dataset: {
    datasetId: 'finance-hard-negative-foundation',
    datasetVersion: 'finance-hard-negative-foundation-v1',
    fingerprint:
      '66bf9b2dbb1a69ca3790501ecfe38dc72c12e4db3471d693e52ab654c8d335e0',
    lifecycle: 'FOUNDATION',
    scope: 'single_public_filing',
    splitPolicy: 'development_only_single_document_fixture',
    caseCount: 20,
    smokeCaseCount: 20,
    hardNegativeCount: 20,
    languageCounts: [
      { label: 'en', count: 16 },
      { label: 'zh-CN', count: 4 },
    ],
    splitCounts: [{ label: 'development', count: 20 }],
    stableEvidenceLabels: true,
    productionCandidateSelectionEligible: false,
  },
  baseline: {
    runId:
      '99d346b5dfd852398ffd9123dbba7224aae1a905e6196ae94aae9a8b4d937b00',
    executedOn: '2026-08-02',
    purpose: 'PIPELINE_SMOKE',
    adapter: 'lexical_bm25',
    configVersion: 'lexical-bm25-smoke-v1',
    configFingerprint:
      '3b61aba17ebb8fa53faaf9f3e8ced9a8341ac8e8cb1b5f08a323a0a669e3e225',
    topK: 10,
    metrics: {
      caseCount: 20,
      recallAt5: 0.75,
      recallAt10: 0.8,
      mrr: 0.561667,
      ndcgAt10: 0.619589,
      hardNegativeCaseCount: 20,
      hardNegativeOutrankRate: 0,
      zeroHitCaseCount: 4,
      failureCaseCount: 5,
    },
    productionRetriever: false,
    semanticModelUsed: false,
    productionCandidateModelsEvaluated: false,
    retrievalQualityClaimable: false,
  },
  languageSlices: [
    {
      language: 'en',
      metrics: {
        caseCount: 16,
        recallAt5: 0.9375,
        recallAt10: 1,
        mrr: 0.702083,
        ndcgAt10: 0.774486,
        hardNegativeCaseCount: 16,
        hardNegativeOutrankRate: 0,
        zeroHitCaseCount: 0,
        failureCaseCount: 1,
      },
    },
    {
      language: 'zh-CN',
      metrics: {
        caseCount: 4,
        recallAt5: 0,
        recallAt10: 0,
        mrr: 0,
        ndcgAt10: 0,
        hardNegativeCaseCount: 4,
        hardNegativeOutrankRate: 0,
        zeroHitCaseCount: 4,
        failureCaseCount: 4,
      },
    },
  ],
  candidateGate: {
    registryVersion: 'embedding-candidates-v1',
    registryFingerprint:
      '751b9b855746b4e3fe69b61365906875c0e98be088fddf562a5be5ea8db4ee10',
    selectionStatus: 'PENDING_HARD_NEGATIVE_EVAL',
    selectedCandidateId: null,
    goldDatasetAvailable: true,
    goldDatasetStatus: 'FOUNDATION_DEVELOPMENT_ONLY',
    selectionEligible: false,
    productionCandidateEvaluationCompleted: false,
    candidateModelIds: ['BAAI/bge-m3', 'Qwen/Qwen3-Embedding-0.6B'],
  },
  limitations: [
    'Only one public company and one annual report are represented.',
    'Lexical BM25 smoke Adapter only; no embedding candidate or reranker was run.',
  ],
} as const

const temporalCorpusFoundation = {
  status: 'TEMPORAL_CORPUS_READY',
  corpus: {
    corpusId: 'temporal_repurchase_foundation',
    corpusVersion: 'temporal_repurchase_foundation_v1',
    fingerprint:
      '2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4',
    frozenOn: '2026-08-03',
    splitPolicy: 'company_event_chain_isolated_v1',
    companyCount: 2,
    documentCount: 10,
    eventCount: 2,
    relationCount: 8,
    developmentDocumentCount: 6,
    heldOutDocumentCount: 4,
  },
  pipeline: {
    reportId: 'temporal_repurchase_foundation_batch',
    reportVersion: 'temporal_repurchase_foundation_batch_v1',
    fingerprint:
      'bc9f07c66edf15a3c350d02e25ee42b1c3cb5dae5e79b531455cfdea28d8007f',
    verifiedOn: '2026-08-03',
    parserConfigVersion: 'pymupdf-v1',
    parserFingerprint:
      'e2898aa120915dfc70605018c2a1f2312ea5a3bfc5ba81e398b06169de57c4e5',
    chunkConfigVersion: 'parent-child-filings-v2',
    chunkConfigFingerprint:
      '6f6a565d1d9685f2f33b2b7bb5c8177ea0b20a542b20105ad0aed0e35bed871e',
    sourceArtifactsVerified: true,
    documentIrArtifactsVerified: true,
    chunkSetArtifactsVerified: true,
    relationEvidenceBlocksVerified: true,
  },
  dataset: {
    datasetId: 'temporal_repurchase_heldout_foundation',
    datasetVersion: 'temporal_repurchase_heldout_foundation_v1',
    fingerprint:
      '3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d',
    scope: 'multi_document_temporal_corpus',
    splitPolicy: 'company_event_chain_isolated_v1',
    sourceDocumentCount: 10,
    caseCount: 16,
    evidenceCount: 21,
    hardNegativeCount: 16,
    developmentCaseCount: 8,
    heldOutCaseCount: 8,
    languageCounts: [
      { label: 'en', count: 12 },
      { label: 'zh-CN', count: 4 },
    ],
    stableEvidenceLabels: true,
    productionCandidateSelectionEligible: false,
  },
  timelines: [
    {
      companyCode: 'AAPL',
      companyName: 'Apple Inc.',
      split: 'development',
      documents: [
        {
          documentId: 'document_apple_2023_10k',
          title: 'Apple Inc. 2023 Form 10-K',
          documentType: '10-K',
          reportPeriod: '2023-FY',
          publishedDate: '2023-11-03',
          split: 'development',
          sourceHash: `sha256:${'1'.repeat(64)}`,
          sourceArtifactStatus: 'ALREADY_PRESENT',
          parseArtifactStatus: 'ALREADY_PRESENT',
          parseStatus: 'PARSED',
          chunkArtifactStatus: 'ALREADY_PRESENT',
          pageCount: 80,
          textBlockCount: 1761,
          parentCount: 198,
          childCount: 288,
          relationEvidenceBlockIds: [],
        },
        {
          documentId: 'document_apple_2024_10k',
          title: 'Apple Inc. 2024 Form 10-K',
          documentType: '10-K',
          reportPeriod: '2024-FY',
          publishedDate: '2024-11-01',
          split: 'development',
          sourceHash: `sha256:${'2'.repeat(64)}`,
          sourceArtifactStatus: 'ALREADY_PRESENT',
          parseArtifactStatus: 'ALREADY_PRESENT',
          parseStatus: 'PARSED',
          chunkArtifactStatus: 'ALREADY_PRESENT',
          pageCount: 121,
          textBlockCount: 2139,
          parentCount: 238,
          childCount: 394,
          relationEvidenceBlockIds: [
            'block_document_apple_2024_10k_p0022_b0027',
          ],
        },
      ],
      events: [
        {
          eventId: 'event_aapl_share_repurchase_progression',
          eventType: 'share_repurchase',
          eventDate: '2023-11-03',
          status: 'IN_PROGRESS',
          title: 'Apple filing-reported share repurchase program progression',
          documentIds: [
            'document_apple_2023_10k',
            'document_apple_2024_10k',
          ],
        },
      ],
      relations: [
        {
          relationId: 'relation_aapl_progress',
          eventId: 'event_aapl_share_repurchase_progression',
          relationType: 'PROGRESSES',
          sourceDocumentId: 'document_apple_2024_10k',
          targetDocumentId: 'document_apple_2023_10k',
          effectiveAt: '2024-11-01T00:00:00Z',
          evidenceBlockId:
            'block_document_apple_2024_10k_p0022_b0027',
          rationale: 'Later filing reports the newer state.',
        },
      ],
    },
    {
      companyCode: 'NVDA',
      companyName: 'NVIDIA Corporation',
      split: 'held_out',
      documents: [
        {
          documentId: 'document_nvidia_fy2025_q1_10q',
          title: 'NVIDIA Corporation FY2025 Q1 Form 10-Q',
          documentType: '10-Q',
          reportPeriod: 'FY2025-Q1',
          publishedDate: '2024-05-29',
          split: 'held_out',
          sourceHash: `sha256:${'3'.repeat(64)}`,
          sourceArtifactStatus: 'ALREADY_PRESENT',
          parseArtifactStatus: 'ALREADY_PRESENT',
          parseStatus: 'PARSED',
          chunkArtifactStatus: 'ALREADY_PRESENT',
          pageCount: 126,
          textBlockCount: 1647,
          parentCount: 188,
          childCount: 377,
          relationEvidenceBlockIds: [],
        },
        {
          documentId: 'document_nvidia_fy2025_q2_10q',
          title: 'NVIDIA Corporation FY2025 Q2 Form 10-Q',
          documentType: '10-Q',
          reportPeriod: 'FY2025-Q2',
          publishedDate: '2024-08-28',
          split: 'held_out',
          sourceHash: `sha256:${'4'.repeat(64)}`,
          sourceArtifactStatus: 'ALREADY_PRESENT',
          parseArtifactStatus: 'ALREADY_PRESENT',
          parseStatus: 'PARSED',
          chunkArtifactStatus: 'ALREADY_PRESENT',
          pageCount: 80,
          textBlockCount: 1135,
          parentCount: 130,
          childCount: 270,
          relationEvidenceBlockIds: [
            'block_document_nvidia_fy2025_q2_10q_p0020_b0009',
          ],
        },
      ],
      events: [
        {
          eventId: 'event_nvda_share_repurchase_progression',
          eventType: 'share_repurchase',
          eventDate: '2024-05-29',
          status: 'IN_PROGRESS',
          title:
            'NVIDIA filing-reported share repurchase program progression',
          documentIds: [
            'document_nvidia_fy2025_q1_10q',
            'document_nvidia_fy2025_q2_10q',
          ],
        },
      ],
      relations: [
        {
          relationId: 'relation_nvda_progress',
          eventId: 'event_nvda_share_repurchase_progression',
          relationType: 'PROGRESSES',
          sourceDocumentId: 'document_nvidia_fy2025_q2_10q',
          targetDocumentId: 'document_nvidia_fy2025_q1_10q',
          effectiveAt: '2024-08-28T00:00:00Z',
          evidenceBlockId:
            'block_document_nvidia_fy2025_q2_10q_p0020_b0009',
          rationale: 'Later filing reports the newer state.',
        },
      ],
    },
  ],
  capabilityBoundary: {
    temporalCorpusReady: true,
    temporalRagAvailable: false,
    productRetrievalAvailable: false,
    productionEmbeddingSelected: false,
    answerGenerationAvailable: false,
    modelSelectionStatus: 'MODEL_SELECTION_NOT_RUN',
    adversarialSplitStatus: 'ADVERSARIAL_SPLIT_DEFERRED',
  },
  limitations: [
    'Two companies and two event chains only.',
    'No production model has been selected.',
  ],
} as const

const document = {
  documentId: 'document_apple_2024_10k',
  companyCode: 'AAPL',
  companyName: 'Apple Inc.',
  title: 'Apple Inc. 2024 Form 10-K',
  documentType: '10-K',
  publishedDate: '2024-11-01',
  sourceName: 'Apple Investor Relations',
  sourceUrl: 'https://example.com/apple-2024-10k.pdf',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  contentUrl: '/api/v1/documents/document_apple_2024_10k/content',
  contentAvailable: true,
}

const snapshot: ResearchTaskSnapshot = {
  taskId: 'task_fixture_apple_2024_buyback',
  traceId: 'trace_fixture_apple_2024_buyback',
  schemaVersion: '1.0',
  query: SUPPORTED_RESEARCH_QUERY,
  route: 'fixture',
  status: 'COMPLETED',
  answer: {
    status: 'ANSWERABLE',
    summary:
      '苹果在 2024 年 5 月宣布新的股票回购计划，董事会授权的回购上限为 1,100 亿美元。',
    claims: [
      {
        claimId: 'claim_buyback_authorization',
        text: '该新增股票回购计划的董事会授权上限为 1,100 亿美元。',
        evidenceIds: ['E1'],
        supportStatus: 'SUPPORTED',
      },
    ],
    calculations: [],
    assumptions: [
      '回答中的金额表示董事会授权上限，不等同于公司已经完成的实际回购金额。',
    ],
    conflicts: [],
    limitations: [
      '当前研究回答仍使用固定公开文档 Fixture，没有执行实时检索、版本判断或模型生成。',
    ],
  },
  citations: [citation],
  documents: [document],
  execution: {
    mode: 'deterministic_fixture',
    retrievalPerformed: false,
    modelCalled: false,
    citationResolution: 'server_fixture',
  },
  trace: [
    {
      sequence: 1,
      code: 'request.validated',
      label: '请求边界已验证',
      detail: '固定问题已验证。',
      status: 'COMPLETED',
    },
  ],
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function getRequestDetails(
  input: RequestInfo | URL,
): { pathname: string } {
  const requestUrl =
    typeof input === 'string'
      ? input
      : input instanceof URL
        ? input.toString()
        : input.url

  return {
    pathname: new URL(requestUrl, 'http://localhost').pathname,
  }
}

describe('AlphaLens M7 research workbench', () => {
  let rejectResearchRequest = false
  let rejectRetrievalEvalRequest = false
  let rejectTemporalCorpusRequest = false

  beforeEach(() => {
    rejectResearchRequest = false
    rejectRetrievalEvalRequest = false
    rejectTemporalCorpusRequest = false
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (input: RequestInfo | URL) => {
          const request = getRequestDetails(input)

          if (request.pathname === '/api/v1/health/live') {
            return Promise.resolve(
              jsonResponse({
                status: 'ok',
                service: 'api',
                environment: 'test',
              }),
            )
          }

          if (request.pathname === '/api/v1/research/tasks') {
            if (rejectResearchRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'fixture_query_not_supported',
                      message: '当前 Fixture 只支持界面中提供的固定研究问题。',
                      supportedQuery: SUPPORTED_RESEARCH_QUERY,
                    },
                  },
                  422,
                ),
              )
            }

            return Promise.resolve(
              jsonResponse(
                {
                  taskId: snapshot.taskId,
                  status: 'COMPLETED',
                  snapshotUrl: `/api/v1/research/tasks/${snapshot.taskId}`,
                  eventsUrl: null,
                },
                201,
              ),
            )
          }

          if (
            request.pathname ===
            `/api/v1/research/tasks/${snapshot.taskId}`
          ) {
            return Promise.resolve(jsonResponse(snapshot))
          }

          if (
            request.pathname ===
            `/api/v1/citations/${citation.citationId}`
          ) {
            return Promise.resolve(jsonResponse({ citation, document }))
          }

          if (
            request.pathname ===
            `/api/v1/documents/${document.documentId}/parse`
          ) {
            return Promise.resolve(jsonResponse(documentParse))
          }

          if (
            request.pathname ===
            `/api/v1/documents/${document.documentId}/chunks`
          ) {
            return Promise.resolve(jsonResponse(documentChunks))
          }

          if (
            request.pathname ===
            `/api/v1/documents/${document.documentId}/index`
          ) {
            return Promise.resolve(jsonResponse(documentIndex))
          }

          if (
            request.pathname ===
            '/api/v1/evaluations/retrieval/foundation'
          ) {
            if (rejectRetrievalEvalRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'retrieval_eval_foundation_integrity_error',
                      message:
                        '评测集、实验报告或候选模型门禁的身份无法验证。',
                    },
                  },
                  500,
                ),
              )
            }
            return Promise.resolve(jsonResponse(retrievalEvalFoundation))
          }

          if (
            request.pathname ===
            '/api/v1/corpora/temporal/foundation'
          ) {
            if (rejectTemporalCorpusRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'temporal_corpus_foundation_integrity_error',
                      message:
                        '时序语料、批处理报告或 held-out 数据集身份无法验证。',
                    },
                  },
                  500,
                ),
              )
            }
            return Promise.resolve(jsonResponse(temporalCorpusFoundation))
          }

          return Promise.resolve(jsonResponse({ detail: 'not found' }, 404))
        },
      ),
    )
  })

  afterEach(() => {
    cleanup()
    queryClient.clear()
    useResearchWorkspaceStore.getState().resetSelection()
    vi.unstubAllGlobals()
  })

  it('runs the fixture and connects a claim to server citation metadata', async () => {
    render(<App />)

    expect(
      screen.getByRole('heading', { name: /一条结论/ }),
    ).toBeInTheDocument()
    expect(screen.getByText(/No retrieval/)).toBeInTheDocument()
    expect(await screen.findByText(/API 已连接/)).toBeInTheDocument()

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByRole('heading', {
        name: /董事会授权的回购上限为 1,100 亿美元/,
      }),
    ).toBeInTheDocument()
    expect(screen.getByText(/Retrieval:\s*not performed/)).toBeInTheDocument()
    expect(
      await screen.findByText(/authorized by the Board to purchase/),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /打开 AlphaLens 快照/ }),
    ).toHaveAttribute('href', document.contentUrl)
    expect(screen.getByRole('link', { name: /打开官方原文/ })).toHaveAttribute(
      'href',
      document.sourceUrl,
    )
    expect(screen.getByText('VALIDATED')).toBeInTheDocument()
    expect(await screen.findByText('PARSED')).toBeInTheDocument()
    expect(screen.getByText('PyMuPDF 1.28.0')).toBeInTheDocument()
    expect(screen.getByText('2,139')).toBeInTheDocument()
    expect(screen.getByText('normalized_top_left')).toBeInTheDocument()
    expect(await screen.findByText('CHUNKED')).toBeInTheDocument()
    expect(screen.getByText('238')).toBeInTheDocument()
    expect(screen.getAllByText('394')).toHaveLength(2)
    expect(screen.getByText('parent-child-v1')).toBeInTheDocument()
    expect(
      screen.getByText(/Budget units, not model tokens/),
    ).toBeInTheDocument()
    expect(await screen.findByText('INDEXED')).toBeInTheDocument()
    expect(screen.getByText('1,024')).toBeInTheDocument()
    expect(screen.getByText('smartcn')).toBeInTheDocument()
    expect(
      screen.getAllByText('PENDING_HARD_NEGATIVE_EVAL'),
    ).toHaveLength(2)
    expect(
      screen.getByText('FOUNDATION_DEVELOPMENT_ONLY'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Gold foundation available/),
    ).toBeInTheDocument()
    expect(await screen.findByText('FOUNDATION_READY')).toBeInTheDocument()
    expect(screen.getByText('20 hard negatives')).toBeInTheDocument()
    expect(screen.getByText('zh-CN')).toBeInTheDocument()
    expect(
      screen.getByText(/Lexical BM25 pipeline smoke/),
    ).toBeInTheDocument()
    expect(
      await screen.findByText('TEMPORAL_CORPUS_READY'),
    ).toBeInTheDocument()
    expect(screen.getByText('10 filings')).toBeInTheDocument()
    expect(screen.getAllByText('2 companies')).toHaveLength(2)
    expect(screen.getByText('8 edges')).toBeInTheDocument()
    expect(screen.getByText('MODEL_SELECTION_NOT_RUN')).toBeInTheDocument()
    expect(screen.getByText('Apple Inc.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /NVDA held_out/ }))
    expect(screen.getByText('NVIDIA Corporation')).toBeInTheDocument()
    expect(screen.getByText('FY2025-Q1')).toBeInTheDocument()
    expect(
      screen.getByText(/Temporal RAG unavailable/),
    ).toBeInTheDocument()
  })

  it('explains the fixture boundary and restores the supported question', async () => {
    rejectResearchRequest = true
    render(<App />)

    const queryInput = screen.getByLabelText('研究问题')
    fireEvent.change(queryInput, {
      target: { value: '请分析微软最近的回购计划。' },
    })
    const queryForm = queryInput.closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByText('当前 Fixture 只支持界面中提供的固定研究问题。'),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '恢复支持的问题' }))

    expect(queryInput).toHaveValue(SUPPORTED_RESEARCH_QUERY)
  })

  it('fails closed when the Eval audit artifacts cannot be verified', async () => {
    rejectRetrievalEvalRequest = true
    render(<App />)

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(await screen.findByText('UNAVAILABLE')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Gold Dataset、Baseline Report 或候选模型门禁的身份无法验证。',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText('FOUNDATION_DEVELOPMENT_ONLY'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Gold foundation available/),
    ).toBeInTheDocument()
    expect(screen.queryByText('FOUNDATION_READY')).not.toBeInTheDocument()
  })

  it('fails closed when temporal corpus identities cannot be verified', async () => {
    rejectTemporalCorpusRequest = true
    render(<App />)

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByText(
        /Corpus、Batch Report 或 held-out Dataset/,
      ),
    ).toBeInTheDocument()
    expect(
      screen.queryByText('TEMPORAL_CORPUS_READY'),
    ).not.toBeInTheDocument()
    expect(
      screen.getByText('FOUNDATION_READY'),
    ).toBeInTheDocument()
  })
})
