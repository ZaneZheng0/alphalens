import type { PDFDocumentProxy } from 'pdfjs-dist'
import pdfWorkerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'

export interface RenderPdfPageOptions {
  pageNumber: number
  canvas: HTMLCanvasElement
  availableWidth: number
  zoom: number
  signal: AbortSignal
}

export interface RenderedPdfPage {
  width: number
  height: number
}

export interface PdfDocumentAdapter {
  numPages: number
  renderPage: (
    options: RenderPdfPageOptions,
  ) => Promise<RenderedPdfPage>
  destroy: () => Promise<void>
}

export async function openPdfDocument(
  contentUrl: string,
  signal: AbortSignal,
): Promise<PdfDocumentAdapter> {
  if (signal.aborted) {
    throw abortError()
  }
  const { getDocument } = await loadPdfJs()
  if (signal.aborted) {
    throw abortError()
  }
  const loadingTask = getDocument({
    url: contentUrl,
    withCredentials: false,
  })
  let destroyPromise: Promise<void> | null = null
  const destroyLoadingTask = () => {
    destroyPromise ??= loadingTask.destroy()
    return destroyPromise
  }
  const abort = () => {
    void destroyLoadingTask().catch(() => undefined)
  }
  signal.addEventListener('abort', abort, { once: true })
  try {
    const document = await loadingTask.promise
    if (signal.aborted) {
      await destroyLoadingTask().catch(() => undefined)
      throw abortError()
    }
    return new BrowserPdfDocument(document, destroyLoadingTask)
  } catch (error) {
    if (signal.aborted) {
      await destroyLoadingTask().catch(() => undefined)
      throw abortError()
    }
    throw error
  } finally {
    signal.removeEventListener('abort', abort)
  }
}

async function loadPdfJs() {
  const pdfJs = await import('pdfjs-dist/legacy/build/pdf.mjs')
  pdfJs.GlobalWorkerOptions.workerSrc = pdfWorkerUrl
  return pdfJs
}

class BrowserPdfDocument implements PdfDocumentAdapter {
  readonly numPages: number
  private readonly document: PDFDocumentProxy
  private readonly destroyDocument: () => Promise<void>

  constructor(
    document: PDFDocumentProxy,
    destroyDocument: () => Promise<void>,
  ) {
    this.document = document
    this.destroyDocument = destroyDocument
    this.numPages = document.numPages
  }

  async renderPage({
    pageNumber,
    canvas,
    availableWidth,
    zoom,
    signal,
  }: RenderPdfPageOptions): Promise<RenderedPdfPage> {
    if (signal.aborted) {
      throw abortError()
    }
    const page = await this.document.getPage(pageNumber)
    try {
      if (signal.aborted) {
        throw abortError()
      }
      const unscaled = page.getViewport({ scale: 1 })
      const fitScale = Math.max(
        0.25,
        Math.min(
          2.5,
          Math.max(availableWidth, 240) / unscaled.width,
        ),
      )
      const viewport = page.getViewport({ scale: fitScale * zoom })
      const outputScale = Math.min(window.devicePixelRatio || 1, 2)
      const context = canvas.getContext('2d', { alpha: false })
      if (!context) {
        throw new Error('PDF canvas 2D context is unavailable')
      }

      canvas.width = Math.max(
        1,
        Math.floor(viewport.width * outputScale),
      )
      canvas.height = Math.max(
        1,
        Math.floor(viewport.height * outputScale),
      )
      canvas.style.width = `${viewport.width}px`
      canvas.style.height = `${viewport.height}px`

      const renderTask = page.render({
        canvas,
        canvasContext: context,
        viewport,
        transform:
          outputScale === 1
            ? undefined
            : [outputScale, 0, 0, outputScale, 0, 0],
      })
      const cancel = () => {
        renderTask.cancel()
      }
      signal.addEventListener('abort', cancel, { once: true })
      try {
        await renderTask.promise
        if (signal.aborted) {
          throw abortError()
        }
        return {
          width: viewport.width,
          height: viewport.height,
        }
      } catch (error) {
        if (signal.aborted) {
          throw abortError()
        }
        throw error
      } finally {
        signal.removeEventListener('abort', cancel)
      }
    } finally {
      page.cleanup()
    }
  }

  async destroy() {
    await this.destroyDocument()
  }
}

function abortError() {
  return new DOMException('PDF operation was aborted', 'AbortError')
}
