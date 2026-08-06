import {
  createAlphaLensApiClient,
  type AlphaLensApiComponents,
} from '@alphalens/api-client'

export type DocumentInventoryDetail =
  AlphaLensApiComponents['schemas']['DocumentInventoryDetail']
export type DocumentInventoryItem =
  AlphaLensApiComponents['schemas']['DocumentInventoryItem']
export type DocumentInventoryList =
  AlphaLensApiComponents['schemas']['DocumentInventoryList']
export type DocumentOperationDetail =
  AlphaLensApiComponents['schemas']['DocumentOperationDetail']
export type DocumentOperationList =
  AlphaLensApiComponents['schemas']['DocumentOperationList']
export type DocumentOperationRequest =
  AlphaLensApiComponents['schemas']['DocumentOperationRequest']
export type DocumentOperationsBoundary =
  AlphaLensApiComponents['schemas']['DocumentOperationsBoundary']

export type DocumentInventoryFilters = {
  search?: string
  companyCode?: string
  split?: 'development' | 'held_out' | 'final_test' | 'adversarial'
  documentType?: '10-K' | '10-Q' | '10-Q/A'
  sourceKind?:
    | 'sec_inline_xbrl_html'
    | 'legacy_official_pdf'
    | 'legacy_correction_pdf'
  parseStatus?: 'PARSED' | 'PARTIALLY_PARSED'
  ingestionStatus?:
    | 'uploaded'
    | 'parsing'
    | 'cleaning'
    | 'chunking'
    | 'embedding'
    | 'indexed'
    | 'failed'
}

export class OperationsApiError extends Error {
  code: string | undefined
  status: number | undefined

  constructor(message: string, code?: string, status?: number) {
    super(message)
    this.name = 'OperationsApiError'
    this.code = code
    this.status = status
  }
}

export async function fetchOperationsBoundary(): Promise<DocumentOperationsBoundary> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET('/api/v1/operations/documents/boundary')
  return unwrap(result, '文档运维边界当前不可用。')
}

export async function fetchDocumentInventory(
  filters: DocumentInventoryFilters,
): Promise<DocumentInventoryList> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET('/api/v1/operations/documents', {
    params: {
      query: {
        search: filters.search,
        company_code: filters.companyCode,
        split: filters.split,
        document_type: filters.documentType,
        source_kind: filters.sourceKind,
        parse_status: filters.parseStatus,
        ingestion_status: filters.ingestionStatus,
        offset: 0,
        limit: 200,
      },
    },
  })
  return unwrap(result, '最终语料文档列表当前不可用。')
}

export async function fetchDocumentInventoryDetail(
  documentId: string,
): Promise<DocumentInventoryDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET('/api/v1/operations/documents/{document_id}', {
    params: { path: { document_id: documentId } },
  })
  return unwrap(result, '文档 Pipeline 身份当前不可用。')
}

export async function fetchDocumentOperationHistory(
  documentId?: string,
): Promise<DocumentOperationList> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET('/api/v1/operations/history', {
    params: {
      query: {
        document_id: documentId,
        limit: 100,
      },
    },
  })
  return unwrap(result, '文档操作历史当前不可用。')
}

export async function createDocumentOperation(
  documentId: string,
  payload: DocumentOperationRequest,
  csrfToken: string,
  idempotencyKey: string,
): Promise<DocumentOperationDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.POST(
    '/api/v1/operations/documents/{document_id}/actions',
    {
      params: {
        path: { document_id: documentId },
        header: { 'Idempotency-Key': idempotencyKey },
      },
      body: payload,
      headers: { 'X-CSRF-Token': csrfToken },
    },
  )
  return unwrap(result, '文档操作创建失败。')
}

function unwrap<Data>(
  result: { data?: Data; error?: unknown; response: Response },
  fallback: string,
): Data {
  if (result.data !== undefined) {
    return result.data
  }
  const detail = extractDetail(result.error)
  throw new OperationsApiError(
    detail.message ?? fallback,
    detail.code,
    result.response.status,
  )
}

function extractDetail(error: unknown): {
  code?: string
  message?: string
} {
  if (!error || typeof error !== 'object' || !('detail' in error)) {
    return {}
  }
  const detail = error.detail
  if (!detail || typeof detail !== 'object') {
    return {}
  }
  return {
    code:
      'code' in detail && typeof detail.code === 'string'
        ? detail.code
        : undefined,
    message:
      'message' in detail && typeof detail.message === 'string'
        ? detail.message
        : undefined,
  }
}
