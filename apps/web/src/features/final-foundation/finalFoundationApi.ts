import {
  createAlphaLensApiClient,
  type AlphaLensApiComponents,
} from '@alphalens/api-client'

export type FinalCorpusFoundationDetail =
  AlphaLensApiComponents['schemas']['FinalCorpusFoundationDetail']
export type FinalEvaluationFoundationDetail =
  AlphaLensApiComponents['schemas']['FinalEvaluationFoundationDetail']

export class FinalFoundationApiError extends Error {
  code: string | undefined

  constructor(message: string, code?: string) {
    super(message)
    this.name = 'FinalFoundationApiError'
    this.code = code
  }
}

export async function fetchFinalCorpusFoundation(): Promise<FinalCorpusFoundationDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET('/api/v1/corpora/final/foundation')
  if (!result.data) {
    const detail = result.error?.detail
    throw new FinalFoundationApiError(
      detail?.message ?? '最终语料、向量 Manifest 或实时索引无法验证。',
      detail?.code,
    )
  }
  return result.data
}

export async function fetchFinalEvaluationFoundation(): Promise<FinalEvaluationFoundationDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET('/api/v1/evaluations/final/foundation')
  if (!result.data) {
    const detail = result.error?.detail
    throw new FinalFoundationApiError(
      detail?.message ?? '最终 Gold Dataset、行情快照或 Holdback 无法验证。',
      detail?.code,
    )
  }
  return result.data
}
