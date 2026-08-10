import type { CSSProperties } from 'react'

import type { ResolvedAnswerCitation } from './agentApi'

const DOCUMENT_ID_PATTERN = /^[a-z0-9][a-z0-9_-]{2,127}$/

export type PdfAnswerCitation = Omit<
  ResolvedAnswerCitation,
  | 'locatorType'
  | 'evidenceType'
  | 'documentId'
  | 'blockId'
  | 'pageIndex'
  | 'pageNumber'
  | 'contentUrl'
  | 'calculationMethod'
> & {
  locatorType: 'pdf_source'
  evidenceType: 'document_text'
  documentId: string
  blockId: string
  pageIndex: number
  pageNumber: number
  contentUrl: string
  calculationMethod: null
}

export interface CitationSelection {
  citation: ResolvedAnswerCitation | null
  citationId: string | null
  routeWasSanitized: boolean
}

export function selectCitationForRoute(
  citations: ResolvedAnswerCitation[],
  requestedCitationId: string | null,
): CitationSelection {
  if (requestedCitationId) {
    const requested = citations.find(
      (citation) => citation.citationId === requestedCitationId,
    )
    if (requested) {
      return {
        citation: requested,
        citationId: requested.citationId,
        routeWasSanitized: false,
      }
    }
  }

  const fallback =
    citations.find((citation) => resolvePdfCitation(citation) !== null) ??
    citations.at(0) ??
    null
  return {
    citation: fallback,
    citationId: fallback?.citationId ?? null,
    routeWasSanitized: requestedCitationId !== fallback?.citationId,
  }
}

export function resolvePdfCitation(
  citation: ResolvedAnswerCitation | null,
): PdfAnswerCitation | null {
  if (
    !citation ||
    citation.locatorType !== 'pdf_source' ||
    citation.evidenceType !== 'document_text' ||
    !citation.documentId ||
    !DOCUMENT_ID_PATTERN.test(citation.documentId) ||
    !citation.blockId ||
    citation.pageIndex === null ||
    citation.pageNumber === null ||
    !Number.isInteger(citation.pageIndex) ||
    !Number.isInteger(citation.pageNumber) ||
    citation.pageIndex < 0 ||
    citation.pageNumber < 1 ||
    !citation.contentUrl ||
    citation.calculationMethod !== null ||
    citation.pageNumber !== citation.pageIndex + 1 ||
    citation.bbox.length === 0
  ) {
    return null
  }

  const expectedContentUrl =
    `/api/v1/documents/${citation.documentId}/content`
  if (
    citation.contentUrl !== expectedContentUrl ||
    citation.bbox.some((rect) => !isValidNormalizedRect(rect))
  ) {
    return null
  }
  return citation as PdfAnswerCitation
}

export function normalizedRectStyle(
  rect: ResolvedAnswerCitation['bbox'][number],
): CSSProperties | null {
  if (!isValidNormalizedRect(rect)) {
    return null
  }
  return {
    left: `${rect.x0 * 100}%`,
    top: `${rect.y0 * 100}%`,
    width: `${(rect.x1 - rect.x0) * 100}%`,
    height: `${(rect.y1 - rect.y0) * 100}%`,
  }
}

export function clampPdfPage(pageNumber: number, pageCount: number) {
  if (!Number.isInteger(pageNumber) || !Number.isInteger(pageCount)) {
    return 1
  }
  return Math.min(Math.max(pageNumber, 1), Math.max(pageCount, 1))
}

function isValidNormalizedRect(
  rect: ResolvedAnswerCitation['bbox'][number],
) {
  return (
    Number.isFinite(rect.x0) &&
    Number.isFinite(rect.y0) &&
    Number.isFinite(rect.x1) &&
    Number.isFinite(rect.y1) &&
    rect.x0 >= 0 &&
    rect.y0 >= 0 &&
    rect.x1 <= 1 &&
    rect.y1 <= 1 &&
    rect.x1 > rect.x0 &&
    rect.y1 > rect.y0
  )
}
