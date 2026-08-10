import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

import { CorrectionResearchWorkbench } from './CorrectionResearchWorkbench'
import {
  type Locale,
  LocaleContext,
} from '../../app/localeContext'
import type {
  CorrectionEvaluationFoundationDetail,
  CorrectionQueryResponse,
} from './correctionApi'

const mocks = vi.hoisted(() => ({
  fetchFoundation: vi.fn(),
  runQuery: vi.fn(),
}))

vi.mock('./correctionApi', async (importOriginal) => {
  const original = await importOriginal<typeof import('./correctionApi')>()
  return {
    ...original,
    fetchCorrectionFoundation: mocks.fetchFoundation,
    runCorrectionQuery: mocks.runQuery,
  }
})

const GOODWILL =
  'financials.goodwill_impairment.three_months_ended_2023_09_30'

const foundation: CorrectionEvaluationFoundationDetail = {
  status: 'CORRECTION_TEMPORAL_FOUNDATION_VALID',
  corpusId: 'transunion_correction_foundation',
  corpusVersion: 'transunion_correction_foundation_v1',
  corpusFingerprint: '1'.repeat(64),
  configVersion: 'correction-aware-temporal-v1',
  configFingerprint: '2'.repeat(64),
  datasetVersion: 'correction_temporal_foundation_v1',
  datasetFingerprint: '3'.repeat(64),
  reportVersion: 'correction_temporal_foundation_v1',
  reportFingerprint: '4'.repeat(64),
  runId: '5'.repeat(64),
  executedOn: '2026-08-05',
  documentCount: 3,
  relationCount: 2,
  correctedFieldCount: 4,
  unchangedFieldCount: 1,
  acceptedFields: [
    {
      fieldPath: GOODWILL,
      fieldLabel: 'Goodwill impairment',
      aliases: ['goodwill impairment', '商誉减值'],
      correctionKind: 'CORRECTED',
    },
    {
      fieldPath: 'financials.revenue.three_months_ended_2023_09_30',
      fieldLabel: 'Revenue',
      aliases: ['revenue', '营收'],
      correctionKind: 'UNCHANGED',
    },
  ],
  aggregate: {
    caseCount: 12,
    developmentCaseCount: 6,
    heldOutCaseCount: 4,
    adversarialCaseCount: 2,
    passedCaseCount: 12,
    statusAccuracy: 1,
    oldValueAccuracy: 1,
    effectiveValueAccuracy: 1,
    adjustmentAccuracy: 1,
    evidenceAccuracy: 1,
    availableScopeAccuracy: 1,
    futureScopeAccuracy: 1,
    relationTypeAccuracy: 1,
    versionStatusAccuracy: 1,
    conflictDetectionAccuracy: 1,
    unchangedPreservationAccuracy: 1,
    noSilentMergeAccuracy: 1,
    relationScopeAccuracy: 1,
    futureLeakageRate: 0,
  },
  realSourceChainEvaluated: true,
  conflictFixtureEvaluated: true,
  futureLeakageChecked: true,
  noSilentMergeChecked: true,
  answerModelEnabled: false,
  finalTestClaimable: false,
  productionApproved: false,
  limitations: ['One real correction chain.'],
}

const resolvedResponse: CorrectionQueryResponse = {
  schemaVersion: '1.0',
  traceId: 'trace-correction-001',
  status: 'RESOLVED',
  message: '已按 As-Of、字段级关系和 no-silent-merge 策略解析有效值。',
  routing: {
    status: 'ROUTED',
    normalizedQuery: 'TransUnion goodwill impairment',
    companyCode: 'TRU',
    companySource: 'EXPLICIT',
    reportPeriod: '2023-Q3',
    reportPeriodSource: 'EXPLICIT',
    fieldPath: GOODWILL,
    fieldLabel: 'Goodwill impairment',
    fieldSource: 'EXPLICIT',
    matchedAliases: [],
    requestedAsOf: '2024-02-01',
    asOfSource: 'EXPLICIT',
    deterministic: true,
    answerModelEnabled: false,
  },
  resolution: {
    status: 'RESOLVED',
    requestedAsOf: '2024-02-01',
    availableDocumentIds: [
      'document_transunion_2023_q3_10q_original',
      'document_transunion_2023_q3_10qa_correction',
    ],
    excludedFutureDocumentIds: [
      'document_transunion_2024_q3_10q_supplement',
    ],
    documents: [
      documentState(
        'document_transunion_2023_q3_10q_original',
        'ORIGINAL',
        'PARTIALLY_CORRECTED',
        '2023-10-24',
        'AVAILABLE',
      ),
      documentState(
        'document_transunion_2023_q3_10qa_correction',
        'CORRECTION',
        'CORRECTION',
        '2024-01-22',
        'AVAILABLE',
      ),
      documentState(
        'document_transunion_2024_q3_10q_supplement',
        'SUPPLEMENT',
        'UNKNOWN',
        '2024-10-24',
        'NOT_YET_AVAILABLE',
      ),
    ],
    relations: [
      {
        relationId: 'relation_corrects',
        relationType: 'CORRECTS',
        scope: 'FIELD_LEVEL',
        sourceDocumentId: 'document_transunion_2023_q3_10qa_correction',
        targetDocumentId: 'document_transunion_2023_q3_10q_original',
        effectiveAt: '2024-01-22T00:00:00Z',
        availability: 'AVAILABLE',
        applied: true,
        evidenceIds: ['evidence_tru_correction_scope'],
        rationale: 'The amendment changes specified fields only.',
      },
      {
        relationId: 'relation_supplements',
        relationType: 'SUPPLEMENTS',
        scope: 'FIELD_LEVEL',
        sourceDocumentId: 'document_transunion_2024_q3_10q_supplement',
        targetDocumentId: 'document_transunion_2023_q3_10qa_correction',
        effectiveAt: '2024-10-24T00:00:00Z',
        availability: 'NOT_YET_AVAILABLE',
        applied: false,
        evidenceIds: ['evidence_tru_supplement_comparative_table'],
        rationale: 'A later filing confirms the restated comparison.',
      },
    ],
    comparison: {
      correctionId: 'correction_tru_goodwill_impairment_q3_2023',
      fieldPath: GOODWILL,
      fieldLabel: 'Goodwill impairment',
      reportPeriod: '2023-Q3',
      unit: 'USD millions',
      oldValue: '495.0',
      correctedValue: '414.0',
      adoptedValue: '414.0',
      adjustment: '-81.0',
      effectiveAt: '2024-01-22T00:00:00Z',
      oldEvidenceId: 'evidence_tru_original_income_table',
      correctedEvidenceId: 'evidence_tru_correction_income_table',
      confirmationEvidenceIds: [],
      valueSource: 'CORRECTION',
      rationale: 'Amendment No. 1 explicitly restates the field.',
    },
    evidence: [
      evidence(
        'evidence_tru_original_income_table',
        'document_transunion_2023_q3_10q_original',
        'ORIGINAL',
        5,
      ),
      evidence(
        'evidence_tru_correction_income_table',
        'document_transunion_2023_q3_10qa_correction',
        'CORRECTION',
        12,
      ),
      evidence(
        'evidence_tru_correction_scope',
        'document_transunion_2023_q3_10qa_correction',
        'CORRECTION',
        3,
      ),
    ],
    conflicts: [],
    preservedUnchangedFields: [
      {
        fieldPath: 'financials.revenue.three_months_ended_2023_09_30',
        fieldLabel: 'Revenue',
        reportPeriod: '2023-Q3',
        unit: 'USD millions',
        value: '968.7',
        evidenceId: 'evidence_tru_original_revenue',
        rationale: 'Revenue is outside the explicit correction scope.',
      },
    ],
    fieldLevelCorrectionApplied: true,
    documentLevelSupersessionApplied: false,
    noSilentMerge: true,
    rationale: 'Amendment No. 1 explicitly restates the field.',
    assumptions: ['Only documents published by As-Of are available.'],
  },
  capabilityBoundary: {
    correctionAwareTemporalRag: true,
    deterministicFieldRouter: true,
    serverOwnedEvidenceLocators: true,
    futureDocumentsExcludedFromEvidence: true,
    fieldLevelNotDocumentLevel: true,
    noSilentMerge: true,
    answerModelEnabled: false,
    arbitraryTableExtraction: false,
    productionApproved: false,
  },
  limitations: ['One real correction chain.'],
}

const clarificationResponse: CorrectionQueryResponse = {
  ...resolvedResponse,
  status: 'NEEDS_CLARIFICATION',
  message: '请提供明确的 As-Of 日期后再解析更正前后的有效值。',
  routing: {
    ...resolvedResponse.routing,
    status: 'NEEDS_CLARIFICATION',
    requestedAsOf: null,
    asOfSource: 'MISSING',
  },
  resolution: null,
}

describe('CorrectionResearchWorkbench', () => {
  beforeEach(() => {
    mocks.fetchFoundation.mockResolvedValue(foundation)
    mocks.runQuery.mockImplementation(
      (request: { asOf?: string | null }) =>
        Promise.resolve(
          request.asOf ? resolvedResponse : clarificationResponse,
        ),
    )
  })

  afterEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it('restores a routed As-Of query and renders the field-level redline', async () => {
    renderWorkbench(
      `/corrections?q=${encodeURIComponent('TransUnion goodwill impairment')}&asOf=2024-02-01&field=${encodeURIComponent(GOODWILL)}`,
    )

    expect(await screen.findByText('$495.0m')).toBeInTheDocument()
    expect(screen.getAllByText('$414.0m')).toHaveLength(2)
    expect(screen.getByText('PARTIALLY_CORRECTED')).toBeInTheDocument()
    expect(screen.getAllByText('FIELD_LEVEL').length).toBeGreaterThanOrEqual(1)
    expect(
      screen.getByText('FIELD_LEVEL ≠ DOCUMENT_LEVEL'),
    ).toBeInTheDocument()
    expect(screen.getByText('Revenue · $968.7m')).toBeInTheDocument()
    expect(screen.getAllByText('不可变 PDF 快照尚不可用。')).toHaveLength(2)
    expect(mocks.runQuery).toHaveBeenCalledWith({
      query: 'TransUnion goodwill impairment',
      asOf: '2024-02-01',
      companyCode: 'TRU',
      reportPeriod: '2023-Q3',
      fieldPath: GOODWILL,
    })
  })

  it('shows an explicit clarification instead of guessing a date', async () => {
    renderWorkbench(
      `/corrections?q=${encodeURIComponent('TransUnion goodwill impairment')}&field=${encodeURIComponent(GOODWILL)}`,
    )

    expect(await screen.findByText('AS-OF REQUIRED')).toBeInTheDocument()
    expect(screen.getByText('系统没有猜测“当前”日期。')).toBeInTheDocument()
    expect(screen.queryByText('$495.0m')).not.toBeInTheDocument()
  })

  it('starts with a localized English example without leaking Chinese copy', () => {
    renderWorkbench('/corrections', 'en-US')

    expect(screen.getByLabelText('Correction question')).toHaveValue(
      "As of 2024-02-01, what was the effective value of TransUnion's Q3 2023 goodwill impairment?",
    )
    expect(document.body).not.toHaveTextContent(/[\u3400-\u9fff]/)
  })
})

function renderWorkbench(
  initialEntry: string,
  locale: Locale = 'zh-CN',
) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <LocaleContext.Provider
      value={{
        locale,
        setLocale: vi.fn(),
        text: (zh, en) => (locale === 'zh-CN' ? zh : en),
      }}
    >
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[initialEntry]}>
          <CorrectionResearchWorkbench />
        </MemoryRouter>
      </QueryClientProvider>
    </LocaleContext.Provider>,
  )
}

function documentState(
  documentId: string,
  role: 'ORIGINAL' | 'CORRECTION' | 'SUPPLEMENT',
  versionStatus: 'PARTIALLY_CORRECTED' | 'CORRECTION' | 'UNKNOWN',
  publishedDate: string,
  availability: 'AVAILABLE' | 'NOT_YET_AVAILABLE',
) {
  return {
    documentId,
    title: `${role} TransUnion filing`,
    documentType: role === 'CORRECTION' ? '10-Q/A' : '10-Q',
    reportPeriod: role === 'SUPPLEMENT' ? '2024-Q3' : '2023-Q3',
    publishedDate,
    role,
    availability,
    versionStatus,
    containsFieldCorrection: role === 'ORIGINAL',
    selectedForRetrieval: availability === 'AVAILABLE',
    contentAvailable: false,
    contentUrl: `/api/v1/documents/${documentId}/content`,
    officialSourceUrl: 'https://investors.transunion.com/filing.pdf',
    sourceHash: `sha256:${'1'.repeat(64)}`,
  }
}

function evidence(
  evidenceId: string,
  documentId: string,
  documentRole: 'ORIGINAL' | 'CORRECTION',
  pageNumber: number,
) {
  return {
    evidenceId,
    documentId,
    documentRole,
    documentTitle: `${documentRole} TransUnion filing`,
    documentType: documentRole === 'CORRECTION' ? '10-Q/A' : '10-Q',
    reportPeriod: '2023-Q3',
    publishedDate:
      documentRole === 'CORRECTION' ? '2024-01-22' : '2023-10-24',
    contentAvailable: false,
    contentUrl: `/api/v1/documents/${documentId}/content`,
    officialSourceUrl: 'https://investors.transunion.com/filing.pdf',
    pageIndex: pageNumber - 1,
    pageNumber,
    sectionPath: ['Financial statements'],
    blockId: `block_${documentId}_p0001_b0001`,
    chunkIds: [`chunk_${'1'.repeat(32)}`],
    bbox: [{ x0: 0.1, y0: 0.2, x1: 0.9, y1: 0.3 }],
    quote: 'Audited source evidence text for the correction comparison.',
  }
}
