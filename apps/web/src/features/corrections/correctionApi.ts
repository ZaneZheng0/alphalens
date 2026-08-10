import {
  createAlphaLensApiClient,
  type AlphaLensApiComponents,
} from '@alphalens/api-client'

export type CorrectionQueryRequest =
  AlphaLensApiComponents['schemas']['CorrectionQueryRequest']
export type CorrectionQueryResponse =
  AlphaLensApiComponents['schemas']['CorrectionQueryResponse']
export type CorrectionResolutionDetail =
  AlphaLensApiComponents['schemas']['CorrectionResolutionDetail']
export type CorrectionEvidenceDetail =
  AlphaLensApiComponents['schemas']['CorrectionEvidenceDetail']
export type CorrectionDocumentTimelineDetail =
  AlphaLensApiComponents['schemas']['CorrectionDocumentTimelineDetail']
export type CorrectionRelationDetail =
  AlphaLensApiComponents['schemas']['CorrectionRelationDetail']
export type CorrectionEvaluationFoundationDetail =
  AlphaLensApiComponents['schemas']['CorrectionEvaluationFoundationDetail']

export class CorrectionApiError extends Error {
  code: string | undefined

  constructor(message: string, code?: string) {
    super(message)
    this.name = 'CorrectionApiError'
    this.code = code
  }
}

export async function runCorrectionQuery(
  request: CorrectionQueryRequest,
): Promise<CorrectionQueryResponse> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.POST(
    '/api/v1/temporal/corrections/query',
    { body: request },
  )

  if (!result.data) {
    const detail = result.error?.detail
    throw new CorrectionApiError(
      detail && 'message' in detail
        ? detail.message
        : '更正时间线查询失败，请检查 API 与冻结语料。',
      detail && 'code' in detail ? detail.code : undefined,
    )
  }
  return result.data
}

export async function fetchCorrectionFoundation(): Promise<CorrectionEvaluationFoundationDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/evaluations/corrections/foundation',
  )

  if (!result.data) {
    const detail = result.error?.detail
    throw new CorrectionApiError(
      detail && 'message' in detail
        ? detail.message
        : 'Correction Eval Dataset 与 Report 无法验证。',
      detail && 'code' in detail ? detail.code : undefined,
    )
  }
  return result.data
}
