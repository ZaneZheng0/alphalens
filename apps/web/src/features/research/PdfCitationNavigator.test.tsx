import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import type { ResolvedAnswerCitation } from './agentApi'
import { PdfCitationNavigator } from './PdfCitationNavigator'
import { openPdfDocument } from './pdfRuntime'

vi.mock('./pdfRuntime', () => ({
  openPdfDocument: vi.fn(),
}))

const mockedOpenPdfDocument = vi.mocked(openPdfDocument)
const renderPage = vi.fn()
const destroyPdf = vi.fn()

beforeEach(() => {
  renderPage.mockResolvedValue({ width: 480, height: 640 })
  destroyPdf.mockResolvedValue(undefined)
  mockedOpenPdfDocument.mockResolvedValue({
    numPages: 44,
    renderPage,
    destroy: destroyPdf,
  })
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    },
  )
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify(documentDetail), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    ),
  )
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
  vi.unstubAllGlobals()
})

it('renders the cited PDF page and projects normalized BBoxes', async () => {
  renderNavigator(pdfCitation)

  expect(
    await screen.findByLabelText('PDF evidence navigator'),
  ).toBeInTheDocument()
  await waitFor(() => {
    expect(renderPage).toHaveBeenCalled()
  })
  expect(mockedOpenPdfDocument).toHaveBeenCalledWith(
    pdfCitation.contentUrl,
    expect.any(AbortSignal),
  )
  expect(renderPage.mock.calls.at(-1)?.[0]).toMatchObject({
    pageNumber: 20,
    availableWidth: 240,
    zoom: 1,
  })
  const highlight = await screen.findByTestId('pdf-highlight-0')
  expect(highlight).toHaveStyle({
    left: '10%',
    top: '20%',
    width: '80%',
    height: '30%',
  })
  expect(screen.getByText(documentDetail.title)).toBeInTheDocument()
  expect(screen.getByText('CURRENT AS-OF')).toBeInTheDocument()
})

it('keeps manual page navigation inside the Viewer and returns to the citation', async () => {
  renderNavigator(pdfCitation)
  await waitFor(() => {
    expect(renderPage).toHaveBeenCalled()
  })

  fireEvent.click(screen.getByRole('button', { name: '下一页' }))
  await waitFor(() => {
    expect(renderPage.mock.calls.at(-1)?.[0]).toMatchObject({
      pageNumber: 21,
    })
  })
  expect(screen.queryByTestId('pdf-highlight-0')).not.toBeInTheDocument()

  fireEvent.click(
    screen.getByRole('button', {
      name: '返回 Citation 页 PDF 20',
    }),
  )
  await waitFor(() => {
    expect(renderPage.mock.calls.at(-1)?.[0]).toMatchObject({
      pageNumber: 20,
    })
  })
  expect(await screen.findByTestId('pdf-highlight-0')).toBeInTheDocument()

  fireEvent.change(screen.getByLabelText('PDF 缩放'), {
    target: { value: '1.5' },
  })
  await waitFor(() => {
    expect(renderPage.mock.calls.at(-1)?.[0]).toMatchObject({
      pageNumber: 20,
      zoom: 1.5,
    })
  })
})

it('renders calculation Citations without opening PDF.js', () => {
  renderNavigator(calculationCitation)

  expect(
    screen.getByLabelText('Calculation evidence navigator'),
  ).toBeInTheDocument()
  expect(
    screen.getByText('close_to_close_after_publication_v1'),
  ).toBeInTheDocument()
  expect(mockedOpenPdfDocument).not.toHaveBeenCalled()
})

it('keeps the Citation but does not load unavailable document content', async () => {
  stubDocumentDetail({
    ...documentDetail,
    contentAvailable: false,
    contentUrl: null,
  })

  renderNavigator(pdfCitation)

  expect(
    await screen.findByText(
      '不可变 PDF 快照尚不可用；保留 Citation，但不尝试渲染。',
    ),
  ).toBeInTheDocument()
  expect(mockedOpenPdfDocument).not.toHaveBeenCalled()
})

it('fails closed when document metadata disagrees with the Citation content URL', async () => {
  stubDocumentDetail({
    ...documentDetail,
    contentUrl:
      '/api/v1/documents/document_nvidia_fy2025_q2_10q/other-content',
  })

  renderNavigator(pdfCitation)

  expect(
    await screen.findByText(
      'Citation 与文档目录身份或 Content URL 不一致，已停止加载。',
    ),
  ).toBeInTheDocument()
  expect(mockedOpenPdfDocument).not.toHaveBeenCalled()
})

it('fails closed when the document endpoint returns another document identity', async () => {
  stubDocumentDetail({
    ...documentDetail,
    documentId: 'document_other',
  })

  renderNavigator(pdfCitation)

  expect(
    await screen.findByText(
      'Citation 与文档目录身份或 Content URL 不一致，已停止加载。',
    ),
  ).toBeInTheDocument()
  expect(mockedOpenPdfDocument).not.toHaveBeenCalled()
})

it('shows an explicit unavailable state when PDF.js rejects the document', async () => {
  mockedOpenPdfDocument.mockRejectedValueOnce(
    new Error('PDF worker unavailable'),
  )

  renderNavigator(pdfCitation)

  expect(
    await screen.findByText('PDF worker unavailable'),
  ).toBeInTheDocument()
})

it('destroys the loaded PDF document when the Viewer unmounts', async () => {
  const rendered = renderNavigator(pdfCitation)
  await waitFor(() => {
    expect(renderPage).toHaveBeenCalled()
  })

  rendered.unmount()

  await waitFor(() => {
    expect(destroyPdf).toHaveBeenCalledTimes(1)
  })
})

it('reports a Citation page outside the loaded PDF without clamping it silently', async () => {
  mockedOpenPdfDocument.mockResolvedValueOnce({
    numPages: 19,
    renderPage,
    destroy: destroyPdf,
  })

  renderNavigator(pdfCitation)

  expect(
    await screen.findByText(
      'Citation 指向 PDF 20，但文档只有 19 页。',
    ),
  ).toBeInTheDocument()
  expect(renderPage).not.toHaveBeenCalled()
})

it('rejects calculation Citations that contain PDF locator fields', () => {
  const invalidCalculation = {
    ...calculationCitation,
    pageIndex: 0,
    pageNumber: 1,
  }
  renderNavigator(invalidCalculation, [pdfCitation, invalidCalculation])

  expect(screen.getByText('LOCATOR REJECTED')).toBeInTheDocument()
  expect(mockedOpenPdfDocument).not.toHaveBeenCalled()
})

it('fails closed for an invalid PDF locator and switches only to allowlisted Citations', () => {
  const onSelectCitation = vi.fn()
  const invalid = {
    ...pdfCitation,
    contentUrl: 'https://example.com/untrusted.pdf',
  }
  renderNavigator(invalid, [invalid, calculationCitation], onSelectCitation)

  expect(screen.getByText('LOCATOR REJECTED')).toBeInTheDocument()
  expect(mockedOpenPdfDocument).not.toHaveBeenCalled()
  fireEvent.click(
    screen.getByRole('button', {
      name: '02C1Calculation',
    }),
  )
  expect(onSelectCitation).toHaveBeenCalledWith(
    calculationCitation.citationId,
  )
})

function renderNavigator(
  selectedCitation: ResolvedAnswerCitation,
  citations: ResolvedAnswerCitation[] = [
    pdfCitation,
    calculationCitation,
  ],
  onSelectCitation = vi.fn(),
) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <PdfCitationNavigator
        citations={citations}
        onSelectCitation={onSelectCitation}
        selectedCitationId={selectedCitation.citationId}
      />
    </QueryClientProvider>,
  )
}

function stubDocumentDetail(value: object) {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify(value), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    ),
  )
}

const pdfCitation: ResolvedAnswerCitation = {
  citationId: 'citation_000000000000000000000001',
  claimId: 'claim_event_summary',
  evidenceId: 'E1',
  evidenceType: 'document_text',
  locatorType: 'pdf_source',
  documentId: 'document_nvidia_fy2025_q2_10q',
  blockId: 'block_document_nvidia_fy2025_q2_10q_p0020_b0008',
  pageIndex: 19,
  pageNumber: 20,
  bbox: [{ x0: 0.1, y0: 0.2, x1: 0.9, y1: 0.5 }],
  quote: 'Share repurchase disclosure.',
  contentUrl:
    '/api/v1/documents/document_nvidia_fy2025_q2_10q/content',
  calculationMethod: null,
}

const calculationCitation: ResolvedAnswerCitation = {
  citationId: 'citation_000000000000000000000002',
  claimId: 'claim_core_conclusion',
  evidenceId: 'C1',
  evidenceType: 'calculation',
  locatorType: 'calculation_record',
  documentId: null,
  blockId: null,
  pageIndex: null,
  pageNumber: null,
  bbox: [],
  quote: 'NVDA -4.97%, SPY 0.96%, excess -5.93%.',
  contentUrl: null,
  calculationMethod: 'close_to_close_after_publication_v1',
}

const documentDetail = {
  manifestId: 'manifest-nvda-q2',
  manifestVerifiedAt: '2026-08-03',
  documentId: 'document_nvidia_fy2025_q2_10q',
  companyCode: 'NVDA',
  companyName: 'NVIDIA Corporation',
  title: 'NVIDIA Corporation FY2025 Q2 Form 10-Q',
  documentType: '10-Q',
  eventType: 'share_repurchase',
  publishedDate: '2024-08-28',
  reportPeriod: 'FY2025 Q2',
  eventDate: '2024-08-28',
  sourceName: 'NVIDIA Investor Relations',
  sourceUrl: 'https://example.com/nvidia-q2.pdf',
  sourceHash: 'a'.repeat(64),
  ingestionStatus: 'VALIDATED',
  contentAvailable: true,
  contentType: 'application/pdf',
  contentLength: 1_000_000,
  ingestedAt: '2026-08-03T00:00:00Z',
  contentUrl:
    '/api/v1/documents/document_nvidia_fy2025_q2_10q/content',
  fileName: 'nvidia-fy2025-q2-10q.pdf',
} as const
