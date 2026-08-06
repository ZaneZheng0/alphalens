import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  createDocumentOperation,
  fetchDocumentInventory,
} from './operationsApi'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('operationsApi', () => {
  it('sends bounded document filters through the generated inventory route', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const request = input instanceof Request ? input : new Request(input)
      const url = new URL(request.url)
      expect(url.pathname).toBe('/api/v1/operations/documents')
      expect(url.searchParams.get('company_code')).toBe('NVDA')
      expect(url.searchParams.get('split')).toBe('held_out')
      expect(url.searchParams.get('ingestion_status')).toBe('indexed')
      expect(url.searchParams.get('limit')).toBe('200')
      return Promise.resolve(
        jsonResponse({
          status: 'DOCUMENT_INVENTORY_READY',
          corpusFingerprint: 'a'.repeat(64),
          totalDocumentCount: 123,
          filteredDocumentCount: 0,
          offset: 0,
          limit: 200,
          documents: [],
          productionApproved: false,
        }),
      )
    })
    vi.stubGlobal('fetch', fetchMock)

    const result = await fetchDocumentInventory({
      companyCode: 'NVDA',
      split: 'held_out',
      ingestionStatus: 'indexed',
    })

    expect(result.totalDocumentCount).toBe(123)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('sends only the typed action plus CSRF and Idempotency headers', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const request = input instanceof Request ? input : new Request(input, init)
      expect(new URL(request.url).pathname).toBe(
        '/api/v1/operations/documents/document-1/actions',
      )
      expect(request.method).toBe('POST')
      expect(request.headers.get('X-CSRF-Token')).toBe('csrf-token')
      expect(request.headers.get('Idempotency-Key')).toBe('m23-operation-001')
      expect(await request.json()).toEqual({ action: 'REPARSE' })
      return jsonResponse(operationResponse())
    })
    vi.stubGlobal('fetch', fetchMock)

    const result = await createDocumentOperation(
      'document-1',
      { action: 'REPARSE' },
      'csrf-token',
      'm23-operation-001',
    )

    expect(result.executionMode).toBe('explicit_cli')
    expect(result.cliRequired).toBe(true)
  })
})

function operationResponse() {
  return {
    operationId: 'op_12345678901234567890123456789012',
    documentId: 'document-1',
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
}

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}
