import {
  type CSSProperties,
  useEffect,
  useRef,
  useState,
} from 'react'

import {
  openPdfDocument,
  type PdfDocumentAdapter,
  type RenderedPdfPage,
} from '../research/pdfRuntime'
import type {
  MultimodalArtifactDetail,
  MultimodalQueryResponse,
} from './multimodalApi'

const ZOOM_LEVELS = [0.75, 1, 1.25, 1.5] as const

type PdfLoadState =
  | { status: 'idle'; document: null; error: null }
  | { status: 'loading'; document: null; error: null }
  | { status: 'ready'; document: PdfDocumentAdapter; error: null }
  | { status: 'error'; document: null; error: string }

export function MultimodalPdfViewer({
  document,
  chartArtifact,
}: {
  document: MultimodalQueryResponse['document']
  chartArtifact: MultimodalArtifactDetail
}) {
  const [zoom, setZoom] =
    useState<(typeof ZOOM_LEVELS)[number]>(1)
  const [pdf, setPdf] = useState<PdfLoadState>({
    status: 'idle',
    document: null,
    error: null,
  })
  const [availableWidth, setAvailableWidth] = useState(720)
  const [renderedPage, setRenderedPage] =
    useState<RenderedPdfPage | null>(null)
  const [renderStatus, setRenderStatus] = useState<
    'idle' | 'rendering' | 'ready' | 'error'
  >('idle')
  const [renderError, setRenderError] = useState<string | null>(null)
  const viewportRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    if (!document.contentAvailable) {
      return
    }
    const controller = new AbortController()
    let activeDocument: PdfDocumentAdapter | null = null
    queueMicrotask(() => {
      if (!controller.signal.aborted) {
        setPdf({ status: 'loading', document: null, error: null })
      }
    })
    void openPdfDocument(document.contentUrl, controller.signal)
      .then((value) => {
        activeDocument = value
        if (!controller.signal.aborted) {
          setPdf({ status: 'ready', document: value, error: null })
        }
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setPdf({
            status: 'error',
            document: null,
            error:
              error instanceof Error
                ? error.message
                : 'PDF.js 无法读取不可变来源。',
          })
        }
      })
    return () => {
      controller.abort()
      if (activeDocument) {
        void activeDocument.destroy()
      }
    }
  }, [document.contentAvailable, document.contentUrl])

  useEffect(() => {
    const element = viewportRef.current
    if (!element) {
      return
    }
    const measure = () => {
      setAvailableWidth(Math.max(element.clientWidth - 32, 240))
    }
    measure()
    if (typeof ResizeObserver === 'undefined') {
      return
    }
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => {
      observer.disconnect()
    }
  }, [])

  useEffect(() => {
    if (
      pdf.status !== 'ready' ||
      !canvasRef.current ||
      availableWidth <= 0
    ) {
      return
    }
    const controller = new AbortController()
    queueMicrotask(() => {
      if (!controller.signal.aborted) {
        setRenderStatus('rendering')
        setRenderError(null)
        setRenderedPage(null)
      }
    })
    void pdf.document
      .renderPage({
        pageNumber: chartArtifact.pageNumber,
        canvas: canvasRef.current,
        availableWidth,
        zoom,
        signal: controller.signal,
      })
      .then((page) => {
        if (!controller.signal.aborted) {
          setRenderedPage(page)
          setRenderStatus('ready')
        }
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setRenderStatus('error')
          setRenderError(
            error instanceof Error
              ? error.message
              : 'PDF 页面渲染失败。',
          )
        }
      })
    return () => {
      controller.abort()
    }
  }, [availableWidth, chartArtifact.pageNumber, pdf, zoom])

  const pageStyle: CSSProperties | undefined = renderedPage
    ? {
        width: `${renderedPage.width}px`,
        height: `${renderedPage.height}px`,
      }
    : undefined
  const highlightStyle = normalizedRectStyle(chartArtifact.bbox)

  return (
    <section
      className="multimodal-pdf"
      aria-label="Multimodal PDF chart locator"
    >
      <header className="multimodal-pdf__header">
        <div>
          <span>PDF.js / server-owned coordinates</span>
          <strong>{document.title}</strong>
        </div>
        <label>
          Zoom
          <select
            aria-label="多模态 PDF 缩放"
            onChange={(event) => {
              setZoom(
                Number(
                  event.target.value,
                ) as (typeof ZOOM_LEVELS)[number],
              )
            }}
            value={zoom}
          >
            {ZOOM_LEVELS.map((level) => (
              <option key={level} value={level}>
                {Math.round(level * 100)}%
              </option>
            ))}
          </select>
        </label>
      </header>

      <div className="multimodal-pdf__viewport" ref={viewportRef}>
        {!document.contentAvailable ? (
          <ViewerState
            message="原始 PDF 尚未进入当前对象存储；图表与表格制品仍可独立检查。"
            status="error"
          />
        ) : null}
        {pdf.status === 'loading' ? (
          <ViewerState message="PDF.js 正在读取不可变来源…" status="loading" />
        ) : null}
        {pdf.status === 'error' ? (
          <ViewerState message={pdf.error} status="error" />
        ) : null}
        {renderStatus === 'rendering' ? (
          <ViewerState
            message={`正在渲染 PDF ${chartArtifact.pageNumber}…`}
            status="loading"
          />
        ) : null}
        {renderStatus === 'error' ? (
          <ViewerState
            message={renderError ?? 'PDF 页面渲染失败。'}
            status="error"
          />
        ) : null}

        {pdf.status === 'ready' ? (
          <div
            className="multimodal-pdf__page"
            data-ready={renderStatus === 'ready'}
            style={pageStyle}
          >
            <canvas aria-label={`PDF page ${chartArtifact.pageNumber}`} ref={canvasRef} />
            {renderStatus === 'ready' && highlightStyle ? (
              <span
                className="multimodal-pdf__highlight"
                aria-label="Chart bounding box"
                style={highlightStyle}
              />
            ) : null}
            <span className="multimodal-pdf__origin">TOP-LEFT / 0,0</span>
            <span className="multimodal-pdf__extent">NORMALIZED / 1,1</span>
          </div>
        ) : null}
      </div>

      <footer className="multimodal-pdf__footer">
        <div>
          <span>Target</span>
          <strong>
            PDF {chartArtifact.pageNumber} / index {chartArtifact.pageIndex}
          </strong>
        </div>
        <div>
          <span>BBox</span>
          <code>
            {formatRect(chartArtifact.bbox)}
          </code>
        </div>
        <a href={document.contentUrl} target="_blank" rel="noreferrer">
          打开不可变 PDF
        </a>
      </footer>
    </section>
  )
}

function ViewerState({
  message,
  status,
}: {
  message: string
  status: 'loading' | 'error'
}) {
  return (
    <div className="multimodal-pdf__state" data-status={status} role="status">
      <span>{status === 'loading' ? 'RENDERING' : 'UNAVAILABLE'}</span>
      <strong>{message}</strong>
    </div>
  )
}

function normalizedRectStyle(
  rect: MultimodalArtifactDetail['bbox'],
): CSSProperties | null {
  if (
    !Number.isFinite(rect.x0) ||
    !Number.isFinite(rect.y0) ||
    !Number.isFinite(rect.x1) ||
    !Number.isFinite(rect.y1) ||
    rect.x0 < 0 ||
    rect.y0 < 0 ||
    rect.x1 > 1 ||
    rect.y1 > 1 ||
    rect.x1 <= rect.x0 ||
    rect.y1 <= rect.y0
  ) {
    return null
  }
  return {
    left: `${rect.x0 * 100}%`,
    top: `${rect.y0 * 100}%`,
    width: `${(rect.x1 - rect.x0) * 100}%`,
    height: `${(rect.y1 - rect.y0) * 100}%`,
  }
}

function formatRect(rect: MultimodalArtifactDetail['bbox']) {
  return [rect.x0, rect.y0, rect.x1, rect.y1]
    .map((value) => value.toFixed(6))
    .join(' · ')
}
