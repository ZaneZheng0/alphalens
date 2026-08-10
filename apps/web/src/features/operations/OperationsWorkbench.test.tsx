import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { OperationsWorkbench } from './OperationsWorkbench'
import type {
  DocumentInventoryDetail,
  DocumentInventoryList,
  DocumentOperationDetail,
  DocumentOperationList,
  DocumentOperationsBoundary,
} from './operationsApi'
import type { SessionDetail } from '../unified-eval/unifiedEvalApi'

const mocks = vi.hoisted(() => ({
  createAdminSession: vi.fn(),
  createDocumentOperation: vi.fn(),
  deleteAdminSession: vi.fn(),
  fetchDocumentInventory: vi.fn(),
  fetchDocumentInventoryDetail: vi.fn(),
  fetchDocumentOperationHistory: vi.fn(),
  fetchOperationsBoundary: vi.fn(),
  fetchSession: vi.fn(),
  readCsrfCookie: vi.fn(),
}))

vi.mock('../unified-eval/unifiedEvalApi', async (importOriginal) => {
  const original = await importOriginal<
    typeof import('../unified-eval/unifiedEvalApi')
  >()
  return {
    ...original,
    createAdminSession: mocks.createAdminSession,
    deleteAdminSession: mocks.deleteAdminSession,
    fetchSession: mocks.fetchSession,
    readCsrfCookie: mocks.readCsrfCookie,
  }
})

vi.mock('./operationsApi', async (importOriginal) => {
  const original = await importOriginal<typeof import('./operationsApi')>()
  return {
    ...original,
    createDocumentOperation: mocks.createDocumentOperation,
    fetchDocumentInventory: mocks.fetchDocumentInventory,
    fetchDocumentInventoryDetail: mocks.fetchDocumentInventoryDetail,
    fetchDocumentOperationHistory: mocks.fetchDocumentOperationHistory,
    fetchOperationsBoundary: mocks.fetchOperationsBoundary,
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
  expiresAt: '2026-08-06T23:00:00Z',
  csrfToken: 'csrf-token',
  debugEvalAccess: true,
  operationsAccess: true,
  sessionPersistence: 'stateless_signed_cookie',
  productionApproved: false,
}

const operation: DocumentOperationDetail = {
  operationId: 'op_12345678901234567890123456789012',
  documentId: 'document_sec_nvda_20240728_10q',
  action: 'REPARSE',
  status: 'QUEUED',
  stage: 'parsing',
  executionMode: 'explicit_cli',
  traceId: 'trace-operation-1',
  requestedAt: '2026-08-06T00:00:00Z',
  startedAt: null,
  completedAt: null,
  failureCode: null,
  publicDetail: 'Explicit CLI required.',
  rowVersion: 1,
  cliRequired: true,
  destructiveSourceDeletePerformed: false,
  runtimeNetworkAccess: false,
}

const inventory: DocumentInventoryList = {
  status: 'DOCUMENT_INVENTORY_READY',
  corpusFingerprint: 'a'.repeat(64),
  totalDocumentCount: 123,
  filteredDocumentCount: 1,
  offset: 0,
  limit: 200,
  productionApproved: false,
  documents: [
    {
      ordinal: 1,
      documentId: operation.documentId,
      title: 'NVIDIA Form 10-Q for 2024-07-28',
      companyCode: 'NVDA',
      companyName: 'NVIDIA Corporation',
      industry: 'technology',
      documentType: '10-Q',
      filingDate: '2024-08-28',
      reportDate: '2024-07-28',
      reportPeriod: 'period-ending-2024-07-28',
      split: 'held_out',
      sourceKind: 'sec_inline_xbrl_html',
      viewerKind: 'pymupdf_html_projection',
      parseStatus: 'PARSED',
      parseQuality: 0.99,
      parentCount: 140,
      childCount: 520,
      evidenceAnchorCount: 1,
      eventChainIds: ['event_nvda_repurchase'],
      ingestionStatus: 'indexed',
      embeddingAvailable: true,
      indexed: true,
      latestOperation: null,
    },
  ],
}

const detail: DocumentInventoryDetail = {
  ...inventory.documents[0],
  sourceUrl: 'https://www.sec.gov/example.htm',
  sourceSha256: 'b'.repeat(64),
  sourceSizeBytes: 100,
  viewerPdfSha256: 'c'.repeat(64),
  viewerPdfSizeBytes: 200,
  viewerPageCount: 80,
  documentIrSha256: 'd'.repeat(64),
  chunkSetSha256: 'e'.repeat(64),
  parserConfigVersion: 'pymupdf-v1',
  parserFingerprint: 'f'.repeat(64),
  chunkConfigVersion: 'parent-child-filings-v2',
  chunkConfigFingerprint: '1'.repeat(64),
  artifactLedger: {
    sourceAvailable: true,
    sourceVerified: true,
    viewerPdfAvailable: true,
    viewerPdfVerified: true,
    documentIrAvailable: true,
    documentIrVerified: true,
    chunkSetAvailable: true,
    chunkSetVerified: true,
    embeddingAvailable: true,
    embeddingVerified: true,
    indexReportAvailable: true,
    indexReportVerified: true,
    completePipelineVerified: true,
  },
  operationHistory: [],
  immutableSourceDeleteAllowed: false,
  runtimeNetworkAccess: false,
  productionApproved: false,
}

const history: DocumentOperationList = {
  status: 'DOCUMENT_OPERATION_HISTORY_READY',
  operations: [],
  operationCount: 0,
  failureCount: 0,
  blockedCount: 0,
  productionApproved: false,
}

const boundary: DocumentOperationsBoundary = {
  status: 'DOCUMENT_OPERATIONS_BOUNDARY_READY',
  environment: 'test',
  actions: ['VERIFY_PIPELINE', 'REPARSE', 'RECHUNK', 'REEMBED', 'REINDEX', 'DELETE'],
  automaticActions: ['VERIFY_PIPELINE'],
  explicitCliActions: ['REPARSE', 'RECHUNK', 'REEMBED', 'REINDEX'],
  blockedActions: ['DELETE'],
  arbitraryExecutionEnabled: false,
  runtimeNetworkAccess: false,
  immutableSourceDeleteAllowed: false,
  productionApproved: false,
}

describe('OperationsWorkbench', () => {
  beforeEach(() => {
    mocks.fetchSession.mockResolvedValue(adminSession)
    mocks.fetchOperationsBoundary.mockResolvedValue(boundary)
    mocks.fetchDocumentInventory.mockResolvedValue(inventory)
    mocks.fetchDocumentInventoryDetail.mockResolvedValue(detail)
    mocks.fetchDocumentOperationHistory.mockResolvedValue(history)
    mocks.readCsrfCookie.mockReturnValue('csrf-token')
    mocks.createDocumentOperation.mockResolvedValue(operation)
  })

  afterEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it('keeps Guest users outside document and operation data', async () => {
    mocks.fetchSession.mockResolvedValueOnce(guestSession)
    renderWorkbench()

    expect(
      await screen.findByRole('heading', { name: /运维不是删除按钮/ }),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Admin password')).toHaveAttribute('type', 'password')
    expect(mocks.fetchDocumentInventory).not.toHaveBeenCalled()
  })

  it('renders the immutable inventory, pipeline rail, and artifact ledger', async () => {
    renderWorkbench()

    const inventoryRegion = await screen.findByRole('region', {
      name: 'Final corpus document inventory',
    })
    expect(within(inventoryRegion).getByText('1 matching records')).toBeInTheDocument()
    expect(screen.getByText('123 immutable documents')).toBeInTheDocument()
    expect(within(inventoryRegion).getByText('NVIDIA Form 10-Q for 2024-07-28')).toBeInTheDocument()
    expect(await screen.findByLabelText('Document ingestion pipeline')).toBeInTheDocument()
    expect(screen.getAllByText('IDENTITY VERIFIED')).toHaveLength(6)
    expect(screen.getByText('disabled')).toBeInTheDocument()
  })

  it('creates only a typed operation with the active CSRF session', async () => {
    renderWorkbench()

    fireEvent.click(
      await screen.findByRole(
        'button',
        { name: 'Queue reparse' },
        { timeout: 5_000 },
      ),
    )
    await waitFor(() => {
      expect(mocks.createDocumentOperation).toHaveBeenCalledWith(
        operation.documentId,
        { action: 'REPARSE' },
        'csrf-token',
        expect.stringContaining('m23-'),
      )
    })
    expect(await screen.findByText(operation.operationId)).toBeInTheDocument()
    expect(screen.getByText(/页面不会执行任何 Shell/)).toBeInTheDocument()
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
      <OperationsWorkbench />
    </QueryClientProvider>,
  )
}
