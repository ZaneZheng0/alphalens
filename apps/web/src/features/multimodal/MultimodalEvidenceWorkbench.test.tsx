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

import { MultimodalEvidenceWorkbench } from './MultimodalEvidenceWorkbench'
import type {
  MultimodalEvaluationFoundationDetail,
  MultimodalQueryRequest,
  MultimodalQueryResponse,
} from './multimodalApi'

const mocks = vi.hoisted(() => ({
  fetchFoundation: vi.fn(),
  runQuery: vi.fn(),
}))

vi.mock('./multimodalApi', async (importOriginal) => {
  const original = await importOriginal<typeof import('./multimodalApi')>()
  return {
    ...original,
    fetchMultimodalFoundation: mocks.fetchFoundation,
    runMultimodalQuery: mocks.runQuery,
  }
})

vi.mock('./MultimodalPdfViewer', () => ({
  MultimodalPdfViewer: () => (
    <div data-testid="multimodal-pdf-viewer">PDF BBox viewer</div>
  ),
}))

const foundation: MultimodalEvaluationFoundationDetail = {
  status: 'MULTIMODAL_EVIDENCE_FOUNDATION_VALID',
  artifactSetId: 'apple_stock_performance_multimodal',
  artifactSetVersion: 'apple_stock_performance_multimodal_v1',
  artifactSetFingerprint: '1'.repeat(64),
  configVersion: 'selective-multimodal-evidence-v1',
  configFingerprint: '2'.repeat(64),
  rendererFingerprint: '3'.repeat(64),
  datasetVersion: 'multimodal_evidence_foundation_v1',
  datasetFingerprint: '4'.repeat(64),
  reportVersion: 'multimodal_evidence_foundation_v1',
  reportFingerprint: '5'.repeat(64),
  runId: '6'.repeat(64),
  executedOn: '2026-08-05',
  documentCount: 1,
  artifactCount: 3,
  targetPageIndexes: [22],
  aggregate: {
    caseCount: 12,
    developmentCaseCount: 4,
    heldOutCaseCount: 4,
    adversarialCaseCount: 4,
    passedCaseCount: 12,
    triggerPrecision: 1,
    triggerRecall: 1,
    targetPageAccuracy: 1,
    visualBboxAccuracy: 1,
    numericAccuracy: 1,
    statusAccuracy: 1,
    failureAbstentionAccuracy: 1,
    textFallbackAccuracy: 1,
    artifactIdentityAccuracy: 1,
    maxVisualCallCompliance: 1,
  },
  realSourcePageEvaluated: true,
  exactTableCellValidationChecked: true,
  textFirstFallbackChecked: true,
  realVlmEnabled: false,
  answerModelEnabled: false,
  finalTestClaimable: false,
  productionApproved: false,
  limitations: ['One audited Apple page.'],
}

const verifiedResponse: MultimodalQueryResponse = {
  schemaVersion: '1.0',
  traceId: 'trace-multimodal-001',
  status: 'VERIFIED',
  message: '目标图表数值已逐项映射到同页权威表格单元格。',
  routing: {
    mode: 'TARGETED_VISUAL',
    triggered: true,
    reasonCodes: ['EXPLICIT_CHART_QUERY', 'INCOMPLETE_TABLE_STRUCTURE'],
    targetPageIndexes: [22],
    pageSignal: {
      pageIndex: 22,
      pageNumber: 23,
      textCharacterCount: 932,
      extractionSucceeded: true,
      lowText: false,
      scannedPage: false,
      tableStructureComplete: false,
      textEvidenceSufficient: true,
    },
    visualCallBudget: 1,
    visualCallCount: 1,
    deterministic: true,
  },
  document: {
    documentId: 'document_apple_2024_10k',
    companyCode: 'AAPL',
    companyName: 'Apple Inc.',
    title: 'Apple Inc. 2024 Form 10-K',
    documentType: '10-K',
    reportPeriod: 'FY2024',
    publishedDate: '2024-11-01',
    sourceHash: `sha256:${'1'.repeat(64)}`,
    documentIrHash: `sha256:${'2'.repeat(64)}`,
    contentAvailable: false,
    contentUrl: '/api/v1/documents/document_apple_2024_10k/content',
    officialSourceUrl: 'https://www.apple.com/filing.pdf',
  },
  artifacts: [
    artifact('page_image', 'page_image', {
      x0: 0,
      y0: 0,
      x1: 1,
      y1: 1,
    }),
    artifact('chart', 'chart', {
      x0: 0.080882,
      y0: 0.157828,
      x1: 0.918301,
      y1: 0.593434,
    }),
    artifact('table', 'table', {
      x0: 0.080882,
      y0: 0.606061,
      x1: 0.918301,
      y1: 0.700758,
    }),
  ],
  table: {
    artifactId: 'artifact_document_apple_2024_10k_p0023_table_00',
    title: 'Cumulative Total Return Source Table',
    headers: ['Series', 'September 2024'],
    rowLabels: [
      'Apple Inc.',
      'S&P 500 Index',
      'Dow Jones U.S. Technology Supersector Index',
    ],
    unit: 'USD indexed value (September 2019 = 100)',
    markdown:
      '| Series | September 2024 |\n| --- | --- |\n| Apple Inc. | $430 |',
    html: '<table><tr><td>$430</td></tr></table>',
    cells: [
      tableCell('apple_inc', 'Apple Inc.', '430', 0),
      tableCell('sp500_index', 'S&P 500 Index', '210', 1),
      tableCell(
        'dow_jones_us_technology_supersector_index',
        'Dow Jones U.S. Technology Supersector Index',
        '322',
        2,
      ),
    ],
    rowCount: 3,
    columnCount: 2,
    structureStatus: 'COMPLETE',
  },
  chart: {
    artifactId: 'artifact_document_apple_2024_10k_p0023_chart_00',
    title: 'Comparison of 5-Year Cumulative Total Return',
    subtitle: 'Among Apple Inc., the S&P 500 and the Dow Jones technology index',
    xAxisLabel: 'Fiscal year-end date',
    yAxisLabel: 'Value of a $100 investment',
    unit: 'USD indexed value (September 2019 = 100)',
    series: [
      chartSeries('apple_inc', 'Apple Inc.', 'solid', '430'),
      chartSeries('sp500_index', 'S&P 500 Index', 'long_dash', '210'),
      chartSeries(
        'dow_jones_us_technology_supersector_index',
        'Dow Jones U.S. Technology Supersector Index',
        'short_dash',
        '322',
      ),
    ],
    sourceTableArtifactId:
      'artifact_document_apple_2024_10k_p0023_table_00',
    nearbyTextEvidenceId: 'apple_stock_performance_context',
  },
  textEvidence: [
    {
      evidenceId: 'apple_stock_performance_context',
      documentId: 'document_apple_2024_10k',
      pageIndex: 22,
      pageNumber: 23,
      blockId: 'block_document_apple_2024_10k_p0023_b0001',
      sectionPath: ['Item 5', 'Company Stock Performance'],
      bbox: [{ x0: 0.08, y0: 0.07, x1: 0.92, y1: 0.14 }],
      quote:
        'The graph assumes $100 was invested in each as of September 27, 2019. Past stock price performance is not necessarily indicative of future performance.',
    },
  ],
  provider: {
    profileId: 'deterministic-offline-visual-acceptance-v1',
    providerKind: 'deterministic_offline_acceptance',
    providerVersion: 'visual-acceptance-v1',
    realVlmEnabled: false,
    modelId: 'none',
    modelSnapshot: null,
    maxCallsPerQuery: 1,
  },
  inspection: {
    status: 'VERIFIED',
    providerCalled: true,
    modelCalled: false,
    artifactId: 'artifact_document_apple_2024_10k_p0023_chart_00',
    requestedPeriod: 'September 2024',
    requestedSeriesKeys: [
      'apple_inc',
      'sp500_index',
      'dow_jones_us_technology_supersector_index',
    ],
    failureCode: null,
    message: 'Offline provider mapped every value to a table Cell.',
    numericValues: [
      numericValue('apple_inc', 'Apple Inc.', '430', 0),
      numericValue('sp500_index', 'S&P 500 Index', '210', 1),
      numericValue(
        'dow_jones_us_technology_supersector_index',
        'Dow Jones U.S. Technology Supersector Index',
        '322',
        2,
      ),
    ],
    exactTableCellValidation: true,
  },
  capabilityBoundary: {
    textFirstSelectiveMultimodal: true,
    oneTargetPageMax: true,
    oneVisualCallMax: true,
    serverOwnedArtifactIdentity: true,
    exactTableCellNumericValidation: true,
    textFallbackPreserved: true,
    realVlmEnabled: false,
    answerModelEnabled: false,
    visualVectorIndexEnabled: false,
    arbitraryVisualQa: false,
    productionApproved: false,
  },
  limitations: ['One audited Apple page.'],
}

const textOnlyResponse: MultimodalQueryResponse = {
  ...verifiedResponse,
  status: 'TEXT_ONLY',
  message: '文本 Evidence 已足以回答该披露说明，未调用视觉 Provider。',
  routing: {
    ...verifiedResponse.routing,
    mode: 'TEXT_ONLY',
    triggered: false,
    reasonCodes: [],
    targetPageIndexes: [],
    pageSignal: {
      ...verifiedResponse.routing.pageSignal,
      tableStructureComplete: true,
    },
    visualCallBudget: 0,
    visualCallCount: 0,
  },
  inspection: {
    ...verifiedResponse.inspection,
    status: 'NOT_CALLED',
    providerCalled: false,
    artifactId: null,
    requestedPeriod: null,
    requestedSeriesKeys: [],
    message: 'Text-first policy retained the trusted text Evidence path.',
    numericValues: [],
  },
}

const failedResponse: MultimodalQueryResponse = {
  ...verifiedResponse,
  status: 'FAILED',
  message:
    '视觉请求无法被权威表格验证；系统保留文本、原始页与历史来源表，但不输出预测或核验结果数字。',
  inspection: {
    ...verifiedResponse.inspection,
    status: 'FAILED',
    requestedPeriod: 'September 2025',
    requestedSeriesKeys: ['apple_inc'],
    failureCode: 'VISUAL_PREDICTION_NOT_SUPPORTED',
    message: 'The chart cannot support future prediction values.',
    numericValues: [],
  },
}

describe('MultimodalEvidenceWorkbench', () => {
  beforeEach(() => {
    mocks.fetchFoundation.mockResolvedValue(foundation)
    mocks.runQuery.mockImplementation((request: MultimodalQueryRequest) => {
      if (request.predictionRequested) {
        return Promise.resolve(failedResponse)
      }
      if (!request.requestedPeriod) {
        return Promise.resolve(textOnlyResponse)
      }
      return Promise.resolve(verifiedResponse)
    })
  })

  afterEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it('restores a routed chart query and highlights exact table cells', async () => {
    renderWorkbench(
      `/multimodal?q=${encodeURIComponent('Show the stock performance chart')}&period=September%202024&series=apple_inc,sp500_index,dow_jones_us_technology_supersector_index`,
    )

    expect((await screen.findAllByText('$430')).length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('$210').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('$322').length).toBeGreaterThanOrEqual(2)
    expect(
      screen.getByText('Every value lands on one accepted Cell'),
    ).toBeInTheDocument()
    expect(screen.getAllByText(/CELL MATCH/)).toHaveLength(3)
    expect(screen.getByText('12/12 passed')).toBeInTheDocument()
    expect(screen.getByTestId('multimodal-pdf-viewer')).toBeInTheDocument()
    expect(mocks.runQuery).toHaveBeenCalledWith({
      query: 'Show the stock performance chart',
      requestedPeriod: 'September 2024',
      requestedSeriesKeys: [
        'apple_inc',
        'sp500_index',
        'dow_jones_us_technology_supersector_index',
      ],
      predictionRequested: false,
    })
  })

  it('keeps the visual path dark for a text-only disclosure question', async () => {
    renderWorkbench(
      `/multimodal?q=${encodeURIComponent('What warning accompanies the historical performance disclosure?')}`,
    )

    expect(await screen.findByText('VISUAL PATH NOT INVOKED')).toBeInTheDocument()
    expect(screen.getAllByText('TEXT_ONLY').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('0/0')).toBeInTheDocument()
    expect(
      screen.getByText(/Past stock price performance is not necessarily/),
    ).toBeInTheDocument()
  })

  it('shows prediction abstention with no visual numeric cards', async () => {
    renderWorkbench(
      `/multimodal?q=${encodeURIComponent("Use the chart to predict Apple's September 2025 value.")}&period=September%202025&series=apple_inc&prediction=true`,
    )

    expect(
      await screen.findByText('VISUAL_PREDICTION_NOT_SUPPORTED'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('No unverified number leaves the boundary'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/CELL MATCH/)).not.toBeInTheDocument()
  })
})

function renderWorkbench(initialEntry: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <MultimodalEvidenceWorkbench />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function artifact(
  suffix: string,
  artifactType: 'page_image' | 'chart' | 'table',
  bbox: { x0: number; y0: number; x1: number; y1: number },
) {
  return {
    artifactId: `artifact_document_apple_2024_10k_p0023_${suffix}_00`,
    artifactType,
    title: `${artifactType} fixture`,
    pageIndex: 22,
    pageNumber: 23,
    sectionPath: ['Item 5', 'Company Stock Performance'],
    bbox,
    sourceBlockIds: ['block_document_apple_2024_10k_p0023_b0001'],
    assetHash: `sha256:${'a'.repeat(64)}`,
    assetSizeBytes: 1024,
    widthPx: 800,
    heightPx: 500,
    contentAvailable: false,
    contentUrl: `/api/v1/multimodal/artifacts/artifact_${suffix}/content`,
    verificationStatus: 'VERIFIED' as const,
  }
}

function tableCell(
  seriesKey: string,
  seriesLabel: string,
  value: string,
  rowIndex: number,
) {
  return {
    datumId: `${seriesKey}_september_2024`,
    rowIndex,
    columnIndex: 1,
    seriesKey,
    seriesLabel,
    periodLabel: 'September 2024',
    value,
    displayValue: `$${value}`,
    unit: 'USD indexed value (September 2019 = 100)',
    sourceBlockId: `block_document_apple_2024_10k_p0023_b00${rowIndex + 17}`,
  }
}

function numericValue(
  seriesKey: string,
  seriesLabel: string,
  value: string,
  rowIndex: number,
) {
  return {
    datumId: `${seriesKey}_september_2024`,
    seriesKey,
    seriesLabel,
    periodLabel: 'September 2024',
    value,
    unit: 'USD indexed value (September 2019 = 100)',
    sourceTableArtifactId:
      'artifact_document_apple_2024_10k_p0023_table_00',
    rowIndex,
    columnIndex: 1,
  }
}

function chartSeries(
  seriesKey: string,
  label: string,
  legendStyle: 'solid' | 'long_dash' | 'short_dash',
  value: string,
) {
  return {
    seriesKey,
    label,
    legendStyle,
    points: [
      { periodLabel: 'September 2019', value: '100' },
      { periodLabel: 'September 2024', value },
    ],
  }
}
