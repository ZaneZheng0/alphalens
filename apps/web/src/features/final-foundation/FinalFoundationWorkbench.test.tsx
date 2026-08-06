import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { FinalFoundationWorkbench } from './FinalFoundationWorkbench'
import type {
  FinalCorpusFoundationDetail,
  FinalEvaluationFoundationDetail,
} from './finalFoundationApi'

const mocks = vi.hoisted(() => ({
  fetchCorpus: vi.fn(),
  fetchEvaluation: vi.fn(),
}))

vi.mock('./finalFoundationApi', async (importOriginal) => {
  const original = await importOriginal<typeof import('./finalFoundationApi')>()
  return {
    ...original,
    fetchFinalCorpusFoundation: mocks.fetchCorpus,
    fetchFinalEvaluationFoundation: mocks.fetchEvaluation,
  }
})

const boundary = {
  finalCorpusReady: true,
  finalDatasetReady: true,
  finalIndexReady: true,
  finalTestTuningForbidden: true,
  runtimeNetworkAccess: false,
  unifiedEvalApproved: false,
  productionApproved: false,
} as const

const corpus: FinalCorpusFoundationDetail = {
  status: 'FINAL_CORPUS_READY',
  corpus: {
    corpusId: 'alphalens_final_corpus',
    corpusVersion: 'alphalens_final_corpus_v1',
    fingerprint: 'a'.repeat(64),
    frozenOn: '2026-08-05',
    splitPolicy: 'company_event_chain_isolated_with_final_holdback_v1',
    companyCount: 11,
    industryCount: 3,
    documentCount: 123,
    eventChainCount: 31,
    parentCount: 21160,
    childCount: 58269,
  },
  splits: [
    split('development', 5, 60, 15, 120, true),
    split('held_out', 3, 36, 9, 40, false),
    split('final_test', 2, 24, 6, 20, false),
    split('adversarial', 1, 3, 1, 20, false),
  ],
  industries: [
    industry('technology', 'XLK', 4, 48),
    industry('financials', 'XLF', 4, 39),
    industry('consumer', 'XLP', 3, 36),
  ],
  sourceBoundary: {
    secHtmlDocumentCount: 110,
    legacyOfficialPdfCount: 10,
    correctionPdfCount: 3,
    sourceHtmlPreserved: true,
    viewerPdfIsProjection: true,
    runtimeAgentNetworkAccess: false,
  },
  index: {
    candidateId: 'qwen3-embedding-0.6b',
    embeddingConfigVersion: 'qwen3-embedding-0.6b-final-corpus-v1',
    embeddingManifestFingerprint: 'b'.repeat(64),
    indexConfigVersion: 'elasticsearch-final-corpus-v1',
    indexReportFingerprint: 'c'.repeat(64),
    indexName: 'alphalens_final_v003_abcdef123456',
    aliasName: 'alphalens_final_corpus_current',
    indexedChildCount: 58269,
    engineVersion: '8.19.0',
    analyzer: 'smartcn',
    mappingMetaVerified: true,
    liveDocumentCountVerified: true,
    liveAliasTargetVerified: true,
  },
  capabilityBoundary: boundary,
  limitations: ['M22 unified approval remains pending.'],
}

const evaluation: FinalEvaluationFoundationDetail = {
  status: 'FINAL_EVALUATION_DATA_READY',
  corpusFingerprint: 'a'.repeat(64),
  dataset: {
    datasetId: 'alphalens_final_gold',
    datasetVersion: 'alphalens_final_gold_v1',
    fingerprint: 'd'.repeat(64),
    caseCount: 200,
    smokeCaseCount: 20,
    finalHoldbackCaseCount: 20,
    evidenceCount: 310,
    hardNegativeCount: 17,
    securityAttackCount: 8,
    categories: [
      label('single_document_fact', 50),
      label('temporal_version', 40),
      label('agent_market', 35),
      label('multimodal', 25),
      label('abstention_clarification', 25),
      label('hard_negative_security', 25),
    ],
    splits: [
      label('development', 120),
      label('held_out', 40),
      label('final_test', 20),
      label('adversarial', 20),
    ],
    annotationMethods: [label('deterministic_source_verified', 197)],
    stableEvidenceLabels: true,
    finalTestTuningForbidden: true,
  },
  market: {
    manifestVersion: 'alphalens_final_market_calculations_v1',
    fingerprint: 'e'.repeat(64),
    configVersion: 'alphalens_final_market_v1',
    calculationMethod: 'first_aligned_close_on_or_after_event_v1',
    calendarCode: 'XNYS',
    companyCount: 10,
    benchmarkSymbols: ['XLF', 'XLK', 'XLP'],
    rawSnapshotCount: 13,
    calculationCount: 35,
    runtimeNetworkAccess: false,
  },
  holdbackFingerprint: 'f'.repeat(64),
  capabilityBoundary: boundary,
  limitations: ['Final-test tuning is forbidden.'],
}

describe('FinalFoundationWorkbench', () => {
  beforeEach(() => {
    mocks.fetchCorpus.mockResolvedValue(corpus)
    mocks.fetchEvaluation.mockResolvedValue(evaluation)
  })

  afterEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it('renders the scaled corpus, sealed split, index, and market ledgers', async () => {
    renderWorkbench()

    expect(await screen.findByText('123')).toBeInTheDocument()
    expect(screen.getByText('200')).toBeInTheDocument()
    expect(screen.getByText('58,269')).toBeInTheDocument()
    expect(screen.getByText('35 resolved Cases')).toBeInTheDocument()
    expect(screen.getByText('SEALED · NO TUNING')).toBeInTheDocument()
    expect(screen.getByText('TUNING OPEN')).toBeInTheDocument()
    expect(screen.getAllByText('TUNING LOCKED')).toHaveLength(3)
    expect(
      screen.getByText('alphalens_final_corpus_current'),
    ).toBeInTheDocument()
    expect(screen.getByText('Production approval')).toBeInTheDocument()
    expect(screen.getByText('FALSE')).toBeInTheDocument()
  })

  it('fails closed instead of rendering a partial ready docket', async () => {
    mocks.fetchCorpus.mockRejectedValueOnce(new Error('missing index'))
    renderWorkbench()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'M21 最终基础无法读取',
    )
    expect(screen.queryByText('58,269')).not.toBeInTheDocument()
  })
})

function renderWorkbench() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <FinalFoundationWorkbench />
    </QueryClientProvider>,
  )
}

function split(
  value: 'development' | 'held_out' | 'final_test' | 'adversarial',
  companyCount: number,
  documentCount: number,
  eventChainCount: number,
  caseCount: number,
  tuningAllowed: boolean,
) {
  return {
    split: value,
    companyCount,
    documentCount,
    eventChainCount,
    caseCount,
    tuningAllowed,
  }
}

function industry(
  value: 'technology' | 'financials' | 'consumer',
  benchmarkSymbol: 'XLK' | 'XLF' | 'XLP',
  companyCount: number,
  documentCount: number,
) {
  return { industry: value, benchmarkSymbol, companyCount, documentCount }
}

function label(value: string, count: number) {
  return { label: value, count }
}
