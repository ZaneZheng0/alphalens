import {
  type CSSProperties,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'

import {
  clampPdfPage,
  normalizedRectStyle,
} from '../research/citationLocator'
import {
  openPdfDocument,
  type PdfDocumentAdapter,
  type RenderedPdfPage,
} from '../research/pdfRuntime'
import type { CorrectionEvidenceDetail } from './correctionApi'

const ZOOM_LEVELS = [0.75, 1, 1.25, 1.5] as const

interface CorrectionComparisonViewerProps {
  originalEvidence: CorrectionEvidenceDetail | null
  comparisonEvidence: CorrectionEvidenceDetail | null
  comparisonLabel: string
}

type PdfLoadState =
  | { status: 'loading'; document: null; error: null }
  | { status: 'ready'; document: PdfDocumentAdapter; error: null }
  | { status: 'error'; document: null; error: string }

export function CorrectionComparisonViewer({
  originalEvidence,
  comparisonEvidence,
  comparisonLabel,
}: CorrectionComparisonViewerProps) {
  const evidenceKey = `${originalEvidence?.evidenceId ?? 'none'}:${comparisonEvidence?.evidenceId ?? 'none'}`
  return (
    <CorrectionComparisonSession
      comparisonEvidence={comparisonEvidence}
      comparisonLabel={comparisonLabel}
      key={evidenceKey}
      originalEvidence={originalEvidence}
    />
  )
}

function CorrectionComparisonSession({
  originalEvidence,
  comparisonEvidence,
  comparisonLabel,
}: CorrectionComparisonViewerProps) {
  const [zoom, setZoom] =
    useState<(typeof ZOOM_LEVELS)[number]>(1)
  const [pageOffset, setPageOffset] = useState(0)
  const [pageCounts, setPageCounts] = useState<Record<string, number>>({})

  const activeEvidence = useMemo(
    () =>
      [originalEvidence, comparisonEvidence].filter(
        (value): value is CorrectionEvidenceDetail => value !== null,
      ),
    [comparisonEvidence, originalEvidence],
  )
  const canMoveBackward = activeEvidence.every(
    (evidence) => evidence.pageNumber + pageOffset > 1,
  )
  const canMoveForward =
    activeEvidence.length > 0 &&
    activeEvidence.every((evidence) => {
      const pageCount = pageCounts[evidence.documentId]
      return (
        pageCount !== undefined &&
        evidence.pageNumber + pageOffset < pageCount
      )
    })
  const handlePageCount = useCallback(
    (documentId: string, pageCount: number) => {
      setPageCounts((current) =>
        current[documentId] === pageCount
          ? current
          : { ...current, [documentId]: pageCount },
      )
    },
    [],
  )

  return (
    <section
      className="correction-comparison"
      aria-label="Original and correction PDF comparison"
    >
      <header className="correction-comparison__header">
        <div>
          <span>M19 / synchronized source light table</span>
          <strong>同一缩放、同一页偏移，两份独立的服务端坐标。</strong>
        </div>
        <div className="correction-comparison__controls">
          <button
            aria-label="同步上一页"
            disabled={!canMoveBackward}
            onClick={() => {
              setPageOffset((current) => current - 1)
            }}
            type="button"
          >
            ←
          </button>
          <button
            className="correction-comparison__reset"
            disabled={pageOffset === 0}
            onClick={() => {
              setPageOffset(0)
            }}
            type="button"
          >
            {pageOffset === 0
              ? 'Evidence pages locked'
              : `Reset offset ${pageOffset > 0 ? '+' : ''}${pageOffset}`}
          </button>
          <button
            aria-label="同步下一页"
            disabled={!canMoveForward}
            onClick={() => {
              setPageOffset((current) => current + 1)
            }}
            type="button"
          >
            →
          </button>
          <label>
            Shared zoom
            <select
              aria-label="双 PDF 共享缩放"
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
        </div>
      </header>

      <div className="correction-comparison__grid">
        <CorrectionPdfPane
          evidence={originalEvidence}
          key={originalEvidence?.evidenceId ?? 'original-empty'}
          label="Original filing"
          onPageCount={handlePageCount}
          pageOffset={pageOffset}
          tone="original"
          zoom={zoom}
        />
        <CorrectionPdfPane
          evidence={comparisonEvidence}
          key={comparisonEvidence?.evidenceId ?? 'comparison-empty'}
          label={comparisonLabel}
          onPageCount={handlePageCount}
          pageOffset={pageOffset}
          tone="correction"
          zoom={zoom}
        />
      </div>
    </section>
  )
}

function CorrectionPdfPane({
  evidence,
  label,
  onPageCount,
  pageOffset,
  tone,
  zoom,
}: {
  evidence: CorrectionEvidenceDetail | null
  label: string
  onPageCount: (documentId: string, pageCount: number) => void
  pageOffset: number
  tone: 'original' | 'correction'
  zoom: (typeof ZOOM_LEVELS)[number]
}) {
  const [pdf, setPdf] = useState<PdfLoadState>(() =>
    initialPdfLoadState(evidence),
  )
  const [availableWidth, setAvailableWidth] = useState(640)
  const [renderedPage, setRenderedPage] =
    useState<RenderedPdfPage | null>(null)
  const [renderStatus, setRenderStatus] = useState<
    'idle' | 'rendering' | 'ready' | 'error'
  >('idle')
  const [renderError, setRenderError] = useState<string | null>(null)
  const viewportRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    if (!evidence || !isLoadableEvidence(evidence)) {
      return
    }

    const controller = new AbortController()
    let activeDocument: PdfDocumentAdapter | null = null
    void openPdfDocument(evidence.contentUrl, controller.signal)
      .then((document) => {
        activeDocument = document
        if (!controller.signal.aborted) {
          setPdf({ status: 'ready', document, error: null })
          onPageCount(evidence.documentId, document.numPages)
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
                : 'PDF.js 无法读取文档。',
          })
        }
      })
    return () => {
      controller.abort()
      if (activeDocument) {
        void activeDocument.destroy()
      }
    }
  }, [evidence, onPageCount])

  useEffect(() => {
    const element = viewportRef.current
    if (!element) {
      return
    }
    const measure = () => {
      setAvailableWidth(Math.max(element.clientWidth - 28, 240))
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

  const pageNumber =
    evidence && pdf.status === 'ready'
      ? clampPdfPage(
          evidence.pageNumber + pageOffset,
          pdf.document.numPages,
        )
      : (evidence?.pageNumber ?? 1)

  useEffect(() => {
    if (
      !evidence ||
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
        pageNumber,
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
  }, [availableWidth, evidence, pageNumber, pdf, zoom])

  const pageStyle: CSSProperties | undefined = renderedPage
    ? {
        width: `${renderedPage.width}px`,
        height: `${renderedPage.height}px`,
      }
    : undefined
  const highlightVisible =
    evidence !== null &&
    pageNumber === evidence.pageNumber &&
    renderStatus === 'ready'

  return (
    <article className="correction-pdf" data-tone={tone}>
      <header>
        <div>
          <span>{label}</span>
          <strong>{evidence?.documentTitle ?? 'No Evidence available'}</strong>
        </div>
        <code>
          {evidence
            ? `PDF ${pageNumber}${pdf.status === 'ready' ? ` / ${pdf.document.numPages}` : ''}`
            : 'NOT AVAILABLE'}
        </code>
      </header>

      <div className="correction-pdf__viewport" ref={viewportRef}>
        {pdf.status === 'loading' ? (
          <ViewerState message="PDF.js 正在读取不可变快照…" status="loading" />
        ) : null}
        {pdf.status === 'error' ? (
          <ViewerState message={pdf.error} status="error" />
        ) : null}
        {renderStatus === 'rendering' ? (
          <ViewerState message={`正在渲染 PDF ${pageNumber}…`} status="loading" />
        ) : null}
        {renderStatus === 'error' ? (
          <ViewerState
            message={renderError ?? 'PDF 页面渲染失败。'}
            status="error"
          />
        ) : null}
        {evidence && pdf.status === 'ready' ? (
          <div
            className="correction-pdf__page"
            data-ready={renderStatus === 'ready'}
            style={pageStyle}
          >
            <canvas aria-label={`${label} PDF page ${pageNumber}`} ref={canvasRef} />
            {highlightVisible
              ? evidence.bbox.map((rect, index) => {
                  const style = normalizedRectStyle(rect)
                  return style ? (
                    <span
                      aria-label={`${label} evidence highlight ${index + 1}`}
                      className="correction-pdf__highlight"
                      key={`${rect.x0}-${rect.y0}-${rect.x1}-${rect.y1}`}
                      style={style}
                    />
                  ) : null
                })
              : null}
          </div>
        ) : null}
      </div>

      {evidence ? (
        <aside className="correction-pdf__dossier">
          <div className="correction-pdf__stamp">
            <span>{evidence.documentRole}</span>
            <strong>{evidence.documentType}</strong>
            <em>{evidence.publishedDate}</em>
          </div>
          <blockquote>{evidence.quote}</blockquote>
          <div className="correction-pdf__locator">
            <span>{evidence.evidenceId}</span>
            <code>{evidence.blockId}</code>
          </div>
          <div className="correction-pdf__actions">
            <a href={evidence.contentUrl} rel="noreferrer" target="_blank">
              打开不可变 PDF
            </a>
            <a
              href={evidence.officialSourceUrl}
              rel="noreferrer"
              target="_blank"
            >
              打开官方来源
            </a>
          </div>
        </aside>
      ) : null}
    </article>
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
    <div className="correction-pdf__state" data-status={status} role="status">
      <i aria-hidden="true" />
      <strong>{message}</strong>
    </div>
  )
}

function initialPdfLoadState(
  evidence: CorrectionEvidenceDetail | null,
): PdfLoadState {
  if (!evidence) {
    return {
      status: 'error',
      document: null,
      error: '当前 As-Of 没有第二份可比较 Evidence。',
    }
  }
  if (!evidence.contentAvailable) {
    return {
      status: 'error',
      document: null,
      error: '不可变 PDF 快照尚不可用。',
    }
  }
  if (!isLoadableEvidence(evidence)) {
    return {
      status: 'error',
      document: null,
      error: '服务端 Content URL 身份不一致，已停止加载。',
    }
  }
  return { status: 'loading', document: null, error: null }
}

function isLoadableEvidence(evidence: CorrectionEvidenceDetail) {
  return (
    evidence.contentAvailable &&
    evidence.contentUrl ===
      `/api/v1/documents/${evidence.documentId}/content`
  )
}
