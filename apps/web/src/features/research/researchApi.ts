import {
  createAlphaLensApiClient,
  type AlphaLensApiComponents,
} from '@alphalens/api-client'

export const SUPPORTED_RESEARCH_QUERY =
  '苹果在 2024 财年年报中披露的 2024 年 5 月新增股票回购授权额度是多少？'

export type ResearchTaskSnapshot =
  AlphaLensApiComponents['schemas']['ResearchTaskSnapshot']
export type CitationDetail =
  AlphaLensApiComponents['schemas']['CitationDetail']
export type DocumentParseDetail =
  AlphaLensApiComponents['schemas']['DocumentParseDetail']
export type DocumentChunkDetail =
  AlphaLensApiComponents['schemas']['DocumentChunkDetail']
export type DocumentIndexDetail =
  AlphaLensApiComponents['schemas']['DocumentIndexDetail']
export type RetrievalEvalFoundationDetail =
  AlphaLensApiComponents['schemas']['RetrievalEvalFoundationDetail']
export type TemporalCorpusFoundationDetail =
  AlphaLensApiComponents['schemas']['TemporalCorpusFoundationDetail']
export type EmbeddingSelectionFoundationDetail =
  AlphaLensApiComponents['schemas']['EmbeddingSelectionFoundationDetail']
export type IndexFoundationDetail =
  AlphaLensApiComponents['schemas']['IndexFoundationDetail']
export type HybridRetrievalFoundationDetail =
  AlphaLensApiComponents['schemas']['HybridRetrievalFoundationDetail']
export type RetrievalDebugCaseDetail =
  AlphaLensApiComponents['schemas']['RetrievalDebugCaseDetail']
export type RerankerSelectionFoundationDetail =
  AlphaLensApiComponents['schemas']['RerankerSelectionFoundationDetail']
export type RerankerDebugCaseDetail =
  AlphaLensApiComponents['schemas']['RerankerDebugCaseDetail']
export type ControlledQueryRequest =
  AlphaLensApiComponents['schemas']['ControlledQueryRequest']
export type ControlledRetrievalResponse =
  AlphaLensApiComponents['schemas']['ControlledRetrievalResponse']

export class ResearchApiError extends Error {
  supportedQuery: string | undefined
  traceId: string | undefined

  constructor(
    message: string,
    supportedQuery?: string,
    traceId?: string,
  ) {
    super(message)
    this.name = 'ResearchApiError'
    this.supportedQuery = supportedQuery
    this.traceId = traceId
  }
}

export async function runFixtureResearch(
  query: string,
): Promise<ResearchTaskSnapshot> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const taskResult = await apiClient.POST('/api/v1/research/tasks', {
    body: {
      query,
      filters: {
        companyCodes: ['AAPL'],
        eventTypes: [],
        documentTypes: [],
      },
      mode: 'fixture',
    },
  })

  if (!taskResult.data) {
    const detail = taskResult.error?.detail
    throw new ResearchApiError(
      detail?.message ?? '研究任务创建失败，请确认 API 已启动。',
      detail?.supportedQuery ?? undefined,
    )
  }

  const snapshotResult = await apiClient.GET(
    '/api/v1/research/tasks/{task_id}',
    {
      params: {
        path: {
          task_id: taskResult.data.taskId,
        },
      },
    },
  )

  if (!snapshotResult.data) {
    throw new ResearchApiError('研究任务已创建，但无法读取结构化结果。')
  }
  if (
    !('route' in snapshotResult.data) ||
    snapshotResult.data.route !== 'fixture'
  ) {
    throw new ResearchApiError('任务已创建，但返回的不是固定研究切片。')
  }

  return snapshotResult.data
}

export async function fetchCitationDetail(
  citationId: string,
): Promise<CitationDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET('/api/v1/citations/{citation_id}', {
    params: {
      path: {
        citation_id: citationId,
      },
    },
  })

  if (!result.data) {
    throw new ResearchApiError('引用元数据无法解析。')
  }

  return result.data
}

export async function fetchDocumentParse(
  documentId: string,
): Promise<DocumentParseDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/documents/{document_id}/parse',
    {
      params: {
        path: {
          document_id: documentId,
        },
      },
    },
  )

  if (!result.data) {
    throw new ResearchApiError('文档解析状态无法验证。')
  }

  return result.data
}

export async function fetchDocumentChunks(
  documentId: string,
): Promise<DocumentChunkDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/documents/{document_id}/chunks',
    {
      params: {
        path: {
          document_id: documentId,
        },
      },
    },
  )

  if (!result.data) {
    throw new ResearchApiError('文档 Context Units 状态无法验证。')
  }

  return result.data
}

export async function fetchDocumentIndex(
  documentId: string,
): Promise<DocumentIndexDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/documents/{document_id}/index',
    {
      params: {
        path: {
          document_id: documentId,
        },
      },
    },
  )

  if (!result.data) {
    throw new ResearchApiError('Embedding 与索引状态无法验证。')
  }

  return result.data
}

export async function fetchRetrievalEvalFoundation(): Promise<RetrievalEvalFoundationDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/evaluations/retrieval/foundation',
  )

  if (!result.data) {
    throw new ResearchApiError('检索评测集与实验报告状态无法验证。')
  }

  return result.data
}

export async function fetchTemporalCorpusFoundation(): Promise<TemporalCorpusFoundationDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/corpora/temporal/foundation',
  )

  if (!result.data) {
    throw new ResearchApiError('时序语料、批处理报告与 held-out 数据集状态无法验证。')
  }

  return result.data
}

export async function fetchEmbeddingSelectionFoundation(): Promise<EmbeddingSelectionFoundationDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/evaluations/embedding-selection/foundation',
  )

  if (!result.data) {
    throw new ResearchApiError('Embedding 候选模型评测与门禁结果无法验证。')
  }

  return result.data
}

export async function fetchIndexFoundation(): Promise<IndexFoundationDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET('/api/v1/indexes/foundation')

  if (!result.data) {
    throw new ResearchApiError('Qwen 语料索引与 Elasticsearch Alias 状态无法验证。')
  }

  return result.data
}

export async function fetchHybridRetrievalFoundation(): Promise<HybridRetrievalFoundationDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/evaluations/retrieval/hybrid/foundation',
  )

  if (!result.data) {
    throw new ResearchApiError('Hybrid Retrieval 冻结评测与 RRF 门禁无法验证。')
  }

  return result.data
}

export async function fetchRetrievalDebugCase(
  caseId: string,
): Promise<RetrievalDebugCaseDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/retrieval/debug/cases/{case_id}',
    {
      params: {
        path: {
          case_id: caseId,
        },
      },
    },
  )

  if (!result.data) {
    throw new ResearchApiError('指定的 Retrieval Debug Case 无法重放。')
  }

  return result.data
}

export async function fetchRerankerSelectionFoundation(): Promise<RerankerSelectionFoundationDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/evaluations/reranker-selection/foundation',
  )

  if (!result.data) {
    throw new ResearchApiError('Reranker 冻结评测、严格门禁与 M10 来源无法验证。')
  }

  return result.data
}

export async function fetchRerankerDebugCase(
  caseId: string,
): Promise<RerankerDebugCaseDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/reranker/debug/cases/{case_id}',
    {
      params: {
        path: {
          case_id: caseId,
        },
      },
    },
  )

  if (!result.data) {
    throw new ResearchApiError('指定的 Reranker Debug Case 无法重放。')
  }

  return result.data
}

export async function runControlledRetrieval(
  request: ControlledQueryRequest,
): Promise<ControlledRetrievalResponse> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.POST('/api/v1/retrieval/query', {
    body: request,
  })

  if (!result.data) {
    const detail = result.error?.detail
    throw new ResearchApiError(
      detail && 'message' in detail
        ? detail.message
        : '受控在线检索失败，请检查 Qwen Runtime 与 Elasticsearch。',
    )
  }

  return result.data
}
