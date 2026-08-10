import { describe, expect, it } from 'vitest'

import type { ResolvedAnswerCitation } from './agentApi'
import {
  clampPdfPage,
  normalizedRectStyle,
  resolvePdfCitation,
  selectCitationForRoute,
} from './citationLocator'

describe('citation locator', () => {
  it('restores an allowlisted route selection and falls back to the first PDF', () => {
    const pdf = citation('citation_pdf', 'pdf_source')
    const calculation = citation(
      'citation_calculation',
      'calculation_record',
    )

    expect(
      selectCitationForRoute([pdf, calculation], 'citation_calculation'),
    ).toEqual({
      citation: calculation,
      citationId: 'citation_calculation',
      routeWasSanitized: false,
    })
    expect(
      selectCitationForRoute(
        [calculation, pdf],
        'citation_not_allowlisted',
      ),
    ).toEqual({
      citation: pdf,
      citationId: 'citation_pdf',
      routeWasSanitized: true,
    })
    expect(selectCitationForRoute([pdf, calculation], null)).toEqual({
      citation: pdf,
      citationId: 'citation_pdf',
      routeWasSanitized: true,
    })
  })

  it('accepts only complete same-origin server-owned PDF locators', () => {
    const valid = citation('citation_pdf', 'pdf_source')
    expect(resolvePdfCitation(valid)?.pageNumber).toBe(20)
    expect(
      resolvePdfCitation({
        ...valid,
        contentUrl: 'https://example.com/filing.pdf',
      }),
    ).toBeNull()
    expect(
      resolvePdfCitation({
        ...valid,
        pageNumber: 21,
      }),
    ).toBeNull()
    expect(
      resolvePdfCitation({
        ...valid,
        documentId: '../documents/other',
        contentUrl: '/api/v1/documents/../documents/other/content',
      }),
    ).toBeNull()
    expect(
      resolvePdfCitation({
        ...valid,
        pageIndex: 19.5,
        pageNumber: 20.5,
      }),
    ).toBeNull()
    expect(
      resolvePdfCitation({
        ...valid,
        bbox: [{ x0: 0.8, y0: 0.2, x1: 0.1, y1: 0.4 }],
      }),
    ).toBeNull()
  })

  it('projects normalized top-left rectangles and clamps pages', () => {
    expect(
      normalizedRectStyle({ x0: 0.1, y0: 0.2, x1: 0.9, y1: 0.5 }),
    ).toEqual({
      left: '10%',
      top: '20%',
      width: '80%',
      height: '30%',
    })
    expect(
      normalizedRectStyle({ x0: 0.9, y0: 0.2, x1: 0.1, y1: 0.5 }),
    ).toBeNull()
    expect(clampPdfPage(0, 50)).toBe(1)
    expect(clampPdfPage(20, 50)).toBe(20)
    expect(clampPdfPage(80, 50)).toBe(50)
  })
})

function citation(
  citationId: string,
  locatorType: 'pdf_source' | 'calculation_record',
): ResolvedAnswerCitation {
  const pdf = locatorType === 'pdf_source'
  return {
    citationId,
    claimId: `claim_${citationId}`,
    evidenceId: pdf ? 'E1' : 'C1',
    evidenceType: pdf ? 'document_text' : 'calculation',
    locatorType,
    documentId: pdf ? 'document_nvidia_fy2025_q2_10q' : null,
    blockId: pdf ? 'block_nvda_q2_p20' : null,
    pageIndex: pdf ? 19 : null,
    pageNumber: pdf ? 20 : null,
    bbox: pdf
      ? [{ x0: 0.1, y0: 0.2, x1: 0.9, y1: 0.5 }]
      : [],
    quote: pdf
      ? 'Share repurchase disclosure.'
      : 'Deterministic event-return calculation.',
    contentUrl: pdf
      ? '/api/v1/documents/document_nvidia_fy2025_q2_10q/content'
      : null,
    calculationMethod: pdf
      ? null
      : 'close_to_close_after_publication_v1',
  }
}
