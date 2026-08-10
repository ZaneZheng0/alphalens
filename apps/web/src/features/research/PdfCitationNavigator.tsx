import { useQuery } from '@tanstack/react-query'
import {
  type CSSProperties,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'

import {
  fetchDocumentDetail,
  type ResolvedAnswerCitation,
} from './agentApi'
import {
  clampPdfPage,
  normalizedRectStyle,
  resolvePdfCitation,
} from './citationLocator'
import {
  openPdfDocument,
  type PdfDocumentAdapter,
  type RenderedPdfPage,
} from './pdfRuntime'

const ZOOM_LEVELS = [0.75, 1, 1.25, 1.5] as const

interface PdfCitationNavigatorProps {
  citations: ResolvedAnswerCitation[]
  selectedCitationId: string | null
  onSelectCitation: (citationId: string) => void
}

type PdfLoadState =
  | { status: 'idle'; document: null; error: null }
  | { status: 'loading'; document: null; error: null }
  | { status: 'ready'; document: PdfDocumentAdapter; error: null }
  | { status: 'error'; document: null; error: string }

export function PdfCitationNavigator({
  citations,
  selectedCitationId,
  onSelectCitation,
}: PdfCitationNavigatorProps) {
  const selectedCitation = useMemo(
    () =>
      citations.find(
        (citation) => citation.citationId === selectedCitationId,
      ) ?? null,
    [citations, selectedCitationId],
  )
  const pdfCitation = resolvePdfCitation(selectedCitation)
  const documentId = pdfCitation?.documentId ?? null
  const documentQuery = useQuery({
    queryKey: ['citation-document', documentId],
    queryFn: () => {
      if (!documentId) {
        throw new Error('Citation document ID is missing')
      }
      return fetchDocumentDetail(documentId)
    },
    enabled: documentId !== null,
  })
  const verifiedContentUrl =
    pdfCitation &&
    documentQuery.data?.documentId === pdfCitation.documentId &&
    documentQuery.data?.contentAvailable &&
    documentQuery.data.contentUrl === pdfCitation.contentUrl
      ? pdfCitation.contentUrl
      : null

  return (
    <section
      className="citation-navigator"
      aria-label="Citation evidence navigator"
    >
      <header className="citation-navigator__header">
        <div>
          <span>M16 / source light table</span>
          <strong>引用不是脚注，而是一条可以打开的坐标。</strong>
        </div>
        <code>
          {citations.filter((citation) => citation.locatorType === 'pdf_source')
            .length}{' '}
          PDF ·{' '}
          {
            citations.filter(
              (citation) => citation.locatorType === 'calculation_record',
            ).length
          }{' '}
          calculation
        </code>
      </header>

      <nav className="citation-navigator__rail" aria-label="Validated Citations">
        {citations.map((citation, index) => (
          <button
            aria-pressed={citation.citationId === selectedCitationId}
            data-locator={citation.locatorType}
            key={citation.citationId}
            onClick={() => {
              onSelectCitation(citation.citationId)
            }}
            type="button"
          >
            <i>{String(index + 1).padStart(2, '0')}</i>
            <span>{citation.evidenceId}</span>
            <strong>
              {citation.locatorType === 'pdf_source'
                ? `PDF ${citation.pageNumber ?? '—'}`
                : 'Calculation'}
            </strong>
          </button>
        ))}
      </nav>

      {!selectedCitation ? (
        <div className="citation-navigator__empty">
          <strong>没有可检查的 Citation</strong>
          <p>只有通过服务端验证的 Citation 才能进入证据台。</p>
        </div>
      ) : selectedCitation.locatorType === 'calculation_record' ? (
        <CalculationCitationRecord citation={selectedCitation} />
      ) : !pdfCitation ? (
        <InvalidPdfLocator citation={selectedCitation} />
      ) : documentQuery.isPending ? (
        <NavigatorLoading message="正在验证文档身份与不可变快照…" />
      ) : documentQuery.isError ? (
        <NavigatorError message="文档身份无法验证，PDF 不会被加载。" />
      ) : !documentQuery.data.contentAvailable ? (
        <NavigatorError message="不可变 PDF 快照尚不可用；保留 Citation，但不尝试渲染。" />
      ) : !verifiedContentUrl ? (
        <NavigatorError message="Citation 与文档目录身份或 Content URL 不一致，已停止加载。" />
      ) : (
        <PdfEvidenceSurface
          citation={pdfCitation}
          contentUrl={verifiedContentUrl}
          document={documentQuery.data}
          key={pdfCitation.citationId}
        />
      )}
    </section>
  )
}

function PdfEvidenceSurface({
  citation,
  contentUrl,
  document,
}: {
  citation: NonNullable<ReturnType<typeof resolvePdfCitation>>
  contentUrl: string
  document: Awaited<ReturnType<typeof fetchDocumentDetail>>
}) {
  const [pdf, setPdf] = useState<PdfLoadState>({
    status: 'loading',
    document: null,
    error: null,
  })
  const [pageNumber, setPageNumber] = useState(citation.pageNumber)
  const [zoom, setZoom] = useState<(typeof ZOOM_LEVELS)[number]>(1)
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
    const controller = new AbortController()
    let activeDocument: PdfDocumentAdapter | null = null
    void openPdfDocument(contentUrl, controller.signal)
      .then((loaded) => {
        activeDocument = loaded
        if (!controller.signal.aborted) {
          setPdf({ status: 'ready', document: loaded, error: null })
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
  }, [contentUrl])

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

  const pageCount = pdf.status === 'ready' ? pdf.document.numPages : 0
  const pageOutOfRange =
    pdf.status === 'ready' && citation.pageNumber > pageCount
  const safePage =
    pageCount > 0 ? clampPdfPage(pageNumber, pageCount) : pageNumber

  useEffect(() => {
    if (
      pdf.status !== 'ready' ||
      pageOutOfRange ||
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
        pageNumber: safePage,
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
  }, [availableWidth, pageOutOfRange, pdf, safePage, zoom])

  const highlightVisible =
    safePage === citation.pageNumber && renderStatus === 'ready'
  const pageStyle: CSSProperties | undefined = renderedPage
    ? {
        width: `${renderedPage.width}px`,
        height: `${renderedPage.height}px`,
      }
    : undefined

  return (
    <div className="pdf-evidence" aria-label="PDF evidence navigator">
      <div className="pdf-evidence__viewer">
        <header>
          <div>
            <span>PDF.js · immutable source</span>
            <strong>{document.fileName}</strong>
          </div>
          <div className="pdf-evidence__controls">
            <button
              aria-label="上一页"
              disabled={
                pdf.status !== 'ready' || pageOutOfRange || safePage <= 1
              }
              onClick={() => {
                setPageNumber((current) =>
                  clampPdfPage(current - 1, pageCount),
                )
              }}
              type="button"
            >
              ←
            </button>
            <span>
              PDF {safePage}
              {pageCount > 0 ? ` / ${pageCount}` : ''}
            </span>
            <button
              aria-label="下一页"
              disabled={
                pdf.status !== 'ready' ||
                safePage >= pageCount ||
                pageOutOfRange
              }
              onClick={() => {
                setPageNumber((current) =>
                  clampPdfPage(current + 1, pageCount),
                )
              }}
              type="button"
            >
              →
            </button>
            <label>
              Zoom
              <select
                aria-label="PDF 缩放"
                onChange={(event) => {
                  setZoom(
                    Number(event.target.value) as (typeof ZOOM_LEVELS)[number],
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

        <div className="pdf-evidence__viewport" ref={viewportRef}>
          {pdf.status === 'loading' ? (
            <NavigatorLoading message="PDF.js 正在读取不可变文档…" compact />
          ) : null}
          {pdf.status === 'error' ? (
            <NavigatorError message={pdf.error} compact />
          ) : null}
          {renderStatus === 'rendering' ? (
            <div className="pdf-evidence__render-status" role="status">
              正在渲染 PDF {safePage}…
            </div>
          ) : null}
          {renderStatus === 'error' ? (
            <NavigatorError
              message={renderError ?? 'PDF 页面渲染失败。'}
              compact
            />
          ) : null}
          {pageOutOfRange ? (
            <NavigatorError
              compact
              message={`Citation 指向 PDF ${citation.pageNumber}，但文档只有 ${pageCount} 页。`}
            />
          ) : (
            <div
              className="pdf-evidence__page"
              data-ready={renderStatus === 'ready'}
              style={pageStyle}
            >
              <canvas aria-label={`PDF page ${safePage}`} ref={canvasRef} />
              {highlightVisible
                ? citation.bbox.map((rect, index) => {
                    const style = normalizedRectStyle(rect)
                    return style ? (
                      <span
                        aria-label={`Citation highlight ${index + 1}`}
                        className="pdf-evidence__highlight"
                        data-testid={`pdf-highlight-${index}`}
                        key={`${rect.x0}-${rect.y0}-${rect.x1}-${rect.y1}`}
                        style={style}
                      />
                    ) : null
                  })
                : null}
            </div>
          )}
        </div>

        {!pageOutOfRange && !highlightVisible && renderStatus === 'ready' ? (
          <button
            className="pdf-evidence__return"
            onClick={() => {
              setPageNumber(citation.pageNumber)
            }}
            type="button"
          >
            返回 Citation 页 PDF {citation.pageNumber}
          </button>
        ) : null}
      </div>

      <aside className="pdf-evidence__dossier">
        <div className="pdf-evidence__stamp">
          <span>{document.companyCode}</span>
          <strong>{document.documentType}</strong>
          <em>{document.ingestionStatus}</em>
        </div>
        <p>Server-resolved locator</p>
        <h3>{document.title}</h3>
        <dl>
          <div>
            <dt>Published</dt>
            <dd>{document.publishedDate}</dd>
          </div>
          <div>
            <dt>Version</dt>
            <dd>CURRENT AS-OF</dd>
          </div>
          <div>
            <dt>Page</dt>
            <dd>
              {citation.pageNumber} / index {citation.pageIndex}
            </dd>
          </div>
          <div>
            <dt>BBox</dt>
            <dd>{citation.bbox.length} normalized rect</dd>
          </div>
        </dl>
        <blockquote>{citation.quote}</blockquote>
        <div className="pdf-evidence__locator">
          <span>{citation.evidenceId}</span>
          <code>{citation.blockId}</code>
        </div>
        <div className="pdf-evidence__source-actions">
          <a href={contentUrl} rel="noreferrer" target="_blank">
            打开不可变 PDF
          </a>
          <a href={document.sourceUrl} rel="noreferrer" target="_blank">
            打开官方来源
          </a>
        </div>
        <p className="pdf-evidence__boundary">
          Highlight 使用 M3 rendered-orientation normalized top-left
          coordinates；浏览器不解析模型生成的页码或坐标。
        </p>
      </aside>
    </div>
  )
}

function CalculationCitationRecord({
  citation,
}: {
  citation: ResolvedAnswerCitation
}) {
  if (
    citation.evidenceType !== 'calculation' ||
    !citation.calculationMethod ||
    citation.documentId !== null ||
    citation.blockId !== null ||
    citation.pageIndex !== null ||
    citation.pageNumber !== null ||
    citation.contentUrl !== null ||
    citation.bbox.length > 0
  ) {
    return <InvalidPdfLocator citation={citation} />
  }
  return (
    <div
      className="calculation-citation"
      aria-label="Calculation evidence navigator"
    >
      <div>
        <span>Deterministic calculation record</span>
        <strong>{citation.evidenceId}</strong>
      </div>
      <blockquote>{citation.quote}</blockquote>
      <dl>
        <div>
          <dt>Method</dt>
          <dd>{citation.calculationMethod}</dd>
        </div>
        <div>
          <dt>Claim</dt>
          <dd>{citation.claimId}</dd>
        </div>
        <div>
          <dt>Source type</dt>
          <dd>server-owned calculation</dd>
        </div>
      </dl>
      <p>
        计算 Citation 没有 PDF 页码或 BBox；事件收益来自版本化行情快照和
        确定性公式。
      </p>
    </div>
  )
}

function InvalidPdfLocator({
  citation,
}: {
  citation: ResolvedAnswerCitation
}) {
  return (
    <div className="citation-navigator__error" role="alert">
      <span>LOCATOR REJECTED</span>
      <strong>服务端 Citation 定位字段不完整</strong>
      <p>
        {citation.citationId} 不会触发 PDF、外部 URL 或坐标渲染。
      </p>
    </div>
  )
}

function NavigatorLoading({
  message,
  compact = false,
}: {
  message: string
  compact?: boolean
}) {
  return (
    <div
      className={
        compact
          ? 'citation-navigator__loading is-compact'
          : 'citation-navigator__loading'
      }
      role="status"
    >
      <i aria-hidden="true" />
      <span>{message}</span>
    </div>
  )
}

function NavigatorError({
  message,
  compact = false,
}: {
  message: string
  compact?: boolean
}) {
  return (
    <div
      className={
        compact
          ? 'citation-navigator__error is-compact'
          : 'citation-navigator__error'
      }
      role="alert"
    >
      <span>PDF UNAVAILABLE</span>
      <strong>{message}</strong>
    </div>
  )
}
