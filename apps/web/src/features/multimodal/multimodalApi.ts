import {
  createAlphaLensApiClient,
  type AlphaLensApiComponents,
} from '@alphalens/api-client'

export type MultimodalQueryRequest =
  AlphaLensApiComponents['schemas']['MultimodalQueryRequest']
export type MultimodalQueryResponse =
  AlphaLensApiComponents['schemas']['MultimodalQueryResponse']
export type MultimodalArtifactDetail =
  AlphaLensApiComponents['schemas']['MultimodalArtifactDetail']
export type MultimodalRectDetail =
  AlphaLensApiComponents['schemas']['MultimodalRectDetail']
export type MultimodalEvaluationFoundationDetail =
  AlphaLensApiComponents['schemas']['MultimodalEvaluationFoundationDetail']

export class MultimodalApiError extends Error {
  code: string | undefined

  constructor(message: string, code?: string) {
    super(message)
    this.name = 'MultimodalApiError'
    this.code = code
  }
}

export async function runMultimodalQuery(
  request: MultimodalQueryRequest,
): Promise<MultimodalQueryResponse> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.POST('/api/v1/multimodal/query', {
    body: request,
  })

  if (!result.data) {
    const detail = result.error?.detail
    throw new MultimodalApiError(
      detail && 'message' in detail
        ? detail.message
        : '多模态证据查询失败，请检查 API 与视觉制品。',
      detail && 'code' in detail ? detail.code : undefined,
    )
  }
  return result.data
}

export async function fetchMultimodalFoundation(): Promise<MultimodalEvaluationFoundationDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/evaluations/multimodal/foundation',
  )

  if (!result.data) {
    const detail = result.error?.detail
    throw new MultimodalApiError(
      detail && 'message' in detail
        ? detail.message
        : 'M20 ArtifactSet、Dataset 与 Report 无法验证。',
      detail && 'code' in detail ? detail.code : undefined,
    )
  }
  return result.data
}
