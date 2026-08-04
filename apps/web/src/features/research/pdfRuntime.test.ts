import type {
  PDFDocumentLoadingTask,
  PDFDocumentProxy,
  PDFPageProxy,
} from 'pdfjs-dist'
import { getDocument } from 'pdfjs-dist/legacy/build/pdf.mjs'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { openPdfDocument } from './pdfRuntime'

vi.mock('pdfjs-dist/legacy/build/pdf.mjs', () => ({
  GlobalWorkerOptions: { workerSrc: '' },
  getDocument: vi.fn(),
}))

const mockedGetDocument = vi.mocked(getDocument)

beforeEach(() => {
  mockedGetDocument.mockReset()
})

describe('PDF.js browser Adapter', () => {
  it('renders one fitted page and destroys the loaded document once', async () => {
    const pageCleanup = vi.fn()
    const pageRender = vi.fn(() => ({
      promise: Promise.resolve(),
      cancel: vi.fn(),
    }))
    const page = {
      cleanup: pageCleanup,
      getViewport: ({ scale }: { scale: number }) => ({
        width: 600 * scale,
        height: 800 * scale,
      }),
      render: pageRender,
    } as unknown as PDFPageProxy
    const documentDestroy = vi.fn(() => Promise.resolve())
    const documentProxy = {
      destroy: documentDestroy,
      getPage: vi.fn(() => Promise.resolve(page)),
      numPages: 80,
    } as unknown as PDFDocumentProxy
    const loadingDestroy = vi.fn(() => Promise.resolve())
    const loadingTask = {
      destroy: loadingDestroy,
      promise: Promise.resolve(documentProxy),
    } as unknown as PDFDocumentLoadingTask
    mockedGetDocument.mockReturnValue(loadingTask)
    const canvas = document.createElement('canvas')
    Object.defineProperty(canvas, 'getContext', {
      value: vi.fn(() => ({})),
    })

    const adapter = await openPdfDocument(
      '/api/v1/documents/document_nvda/content',
      new AbortController().signal,
    )
    const rendered = await adapter.renderPage({
      pageNumber: 20,
      canvas,
      availableWidth: 300,
      zoom: 1.5,
      signal: new AbortController().signal,
    })

    expect(mockedGetDocument).toHaveBeenCalledWith({
      url: '/api/v1/documents/document_nvda/content',
      withCredentials: false,
    })
    expect(rendered).toEqual({ width: 450, height: 600 })
    expect(canvas.width).toBe(450)
    expect(canvas.height).toBe(600)
    expect(pageRender).toHaveBeenCalledTimes(1)
    expect(pageCleanup).toHaveBeenCalledTimes(1)

    await adapter.destroy()

    expect(documentDestroy).toHaveBeenCalledTimes(1)
    expect(loadingDestroy).not.toHaveBeenCalled()
  })

  it('destroys an in-flight loading task and reports AbortError', async () => {
    let rejectLoading: (reason: Error) => void = () => undefined
    const loadingPromise = new Promise<PDFDocumentProxy>((_, reject) => {
      rejectLoading = reject
    })
    const loadingDestroy = vi.fn(() => {
      rejectLoading(new Error('loading task destroyed'))
      return Promise.resolve()
    })
    mockedGetDocument.mockReturnValue({
      destroy: loadingDestroy,
      promise: loadingPromise,
    } as unknown as PDFDocumentLoadingTask)
    const controller = new AbortController()

    const openPromise = openPdfDocument(
      '/api/v1/documents/document_nvda/content',
      controller.signal,
    )
    await vi.waitFor(() => {
      expect(mockedGetDocument).toHaveBeenCalledTimes(1)
    })
    controller.abort()

    await expect(openPromise).rejects.toMatchObject({ name: 'AbortError' })
    expect(loadingDestroy).toHaveBeenCalledTimes(1)
  })

  it('cancels an in-flight page render and always cleans up the page', async () => {
    let signalRenderStarted: () => void = () => undefined
    const renderStarted = new Promise<void>((resolve) => {
      signalRenderStarted = resolve
    })
    let rejectRender: (reason: Error) => void = () => undefined
    const pendingRender = new Promise<void>((_, reject) => {
      rejectRender = reject
    })
    const cancelRender = vi.fn(() => {
      rejectRender(new Error('render cancelled'))
    })
    const pageCleanup = vi.fn()
    const page = {
      cleanup: pageCleanup,
      getViewport: ({ scale }: { scale: number }) => ({
        width: 600 * scale,
        height: 800 * scale,
      }),
      render: vi.fn(() => {
        signalRenderStarted()
        return {
          promise: pendingRender,
          cancel: cancelRender,
        }
      }),
    } as unknown as PDFPageProxy
    const documentProxy = {
      destroy: vi.fn(() => Promise.resolve()),
      getPage: vi.fn(() => Promise.resolve(page)),
      numPages: 80,
    } as unknown as PDFDocumentProxy
    mockedGetDocument.mockReturnValue({
      destroy: vi.fn(() => Promise.resolve()),
      promise: Promise.resolve(documentProxy),
    } as unknown as PDFDocumentLoadingTask)
    const canvas = document.createElement('canvas')
    Object.defineProperty(canvas, 'getContext', {
      value: vi.fn(() => ({})),
    })
    const adapter = await openPdfDocument(
      '/api/v1/documents/document_nvda/content',
      new AbortController().signal,
    )
    const controller = new AbortController()

    const renderPromise = adapter.renderPage({
      pageNumber: 20,
      canvas,
      availableWidth: 300,
      zoom: 1,
      signal: controller.signal,
    })
    await renderStarted
    controller.abort()

    await expect(renderPromise).rejects.toMatchObject({
      name: 'AbortError',
    })
    expect(cancelRender).toHaveBeenCalledTimes(1)
    expect(pageCleanup).toHaveBeenCalledTimes(1)
  })
})
