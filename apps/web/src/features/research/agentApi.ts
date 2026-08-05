import {
  createAlphaLensApiClient,
  type AlphaLensApiComponents,
} from '@alphalens/api-client'

import { ResearchApiError } from './researchApi'

export type AgentTaskCreatedResponse =
  AlphaLensApiComponents['schemas']['AgentTaskCreatedResponse']
export type AgentTaskSnapshot =
  AlphaLensApiComponents['schemas']['AgentTaskSnapshot']
export type AgentTaskEvent =
  AlphaLensApiComponents['schemas']['AgentTaskEventDetail']
export type AgentToolCall =
  AlphaLensApiComponents['schemas']['AgentToolCallDetail']
export type AgentTaskStatus = AgentTaskSnapshot['status']
export type AgentResearchFilters =
  AlphaLensApiComponents['schemas']['ResearchFilters']
export type AgentQueryBundle =
  AlphaLensApiComponents['schemas']['AgentQueryBundleDetail']
export type AgentTaskHistoryResponse =
  AlphaLensApiComponents['schemas']['AgentTaskHistoryResponse']
export type AgentTaskSummary =
  AlphaLensApiComponents['schemas']['AgentTaskSummaryDetail']
export type MarketEventPoint =
  AlphaLensApiComponents['schemas']['MarketEventPointDetail']
export type MarketQueryAudit =
  AlphaLensApiComponents['schemas']['MarketQueryAuditDetail']
export type ResearchAnswer = NonNullable<AgentTaskSnapshot['answer']>
export type ResolvedAnswerCitation = AgentTaskSnapshot['citations'][number]
export type AnswerValidationReport = NonNullable<
  AgentTaskSnapshot['validation']
>
export type DocumentDetail =
  AlphaLensApiComponents['schemas']['DocumentDetail']

export interface CreateAgentTaskInput {
  query: string
  filters: AgentResearchFilters
}

export const DEFAULT_AGENT_QUERY =
  '截至 2025-05-02，Apple 回购披露后二十个交易日相对 SPY 的超额收益是多少？'

export const DEFAULT_AGENT_FILTERS: AgentResearchFilters = {
  companyCodes: ['AAPL'],
  dateFrom: '2025-04-01',
  dateTo: '2025-05-31',
  asOf: '2025-05-02',
  eventTypes: ['share_repurchase'],
  documentTypes: ['10-Q'],
  benchmark: 'SPY',
  windowSessions: 20,
}

export function cloneAgentFilters(
  filters: AgentResearchFilters,
): AgentResearchFilters {
  return {
    ...filters,
    companyCodes: [...filters.companyCodes],
    eventTypes: [...filters.eventTypes],
    documentTypes: [...filters.documentTypes],
  }
}

export async function createAgentTask({
  query,
  filters,
}: CreateAgentTaskInput): Promise<AgentTaskCreatedResponse> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.POST('/api/v1/research/tasks', {
    body: {
      query,
      filters,
      mode: 'user',
    },
  })

  if (!result.data || result.data.status !== 'QUEUED') {
    throw apiError(
      result.error,
      'Agent 任务创建失败，请检查研究条件与 API 状态。',
    )
  }

  return result.data
}

export async function fetchAgentTask(
  taskId: string,
): Promise<AgentTaskSnapshot> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET(
    '/api/v1/research/tasks/{task_id}',
    {
      params: {
        path: {
          task_id: taskId,
        },
      },
    },
  )

  if (!result.data || !('taskStore' in result.data)) {
    throw apiError(result.error, '无法读取 Agent Task Snapshot。')
  }

  return result.data
}

export async function fetchAgentTaskHistory(
  limit = 12,
): Promise<AgentTaskHistoryResponse> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET('/api/v1/research/tasks/history', {
    params: {
      query: {
        limit,
      },
    },
  })
  if (
    !result.data ||
    !('tasks' in result.data) ||
    !Array.isArray(result.data.tasks)
  ) {
    throw apiError(result.error, '无法读取最近研究任务。')
  }
  return result.data
}

export async function rerunAgentTask(
  taskId: string,
): Promise<AgentTaskCreatedResponse> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.POST(
    '/api/v1/research/tasks/{task_id}/rerun',
    {
      params: {
        path: {
          task_id: taskId,
        },
      },
    },
  )
  if (!result.data) {
    throw apiError(result.error, '无法重新运行该研究任务。')
  }
  return result.data
}

export async function retryAgentTaskFailedStep(
  taskId: string,
): Promise<AgentTaskCreatedResponse> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.POST(
    '/api/v1/research/tasks/{task_id}/retry-failed-step',
    {
      params: {
        path: {
          task_id: taskId,
        },
      },
    },
  )
  if (!result.data) {
    throw apiError(result.error, '无法从失败步骤继续任务。')
  }
  return result.data
}

export async function fetchDocumentDetail(
  documentId: string,
): Promise<DocumentDetail> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.GET('/api/v1/documents/{document_id}', {
    params: {
      path: {
        document_id: documentId,
      },
    },
  })
  if (!result.data) {
    throw apiError(
      result.error,
      '无法读取 Citation 对应的文档身份。',
    )
  }
  return result.data
}

export async function cancelAgentTask(taskId: string) {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.POST(
    '/api/v1/research/tasks/{task_id}/cancel',
    {
      params: {
        path: {
          task_id: taskId,
        },
      },
    },
  )

  if (!result.data) {
    throw apiError(result.error, 'Agent 取消请求失败。')
  }
  return result.data
}

interface StreamAgentEventsOptions {
  taskId: string
  afterSequence: number
  signal: AbortSignal
  onEvent: (event: AgentTaskEvent) => void
}

export async function streamAgentEvents({
  taskId,
  afterSequence,
  signal,
  onEvent,
}: StreamAgentEventsOptions): Promise<void> {
  const response = await fetch(
    `/api/v1/research/tasks/${encodeURIComponent(taskId)}/events?after_sequence=${afterSequence}`,
    {
      headers: {
        Accept: 'text/event-stream',
      },
      signal,
    },
  )
  if (!response.ok) {
    const detail = await readResponseError(response)
    throw new ResearchApiError(
      detail?.message ??
        (response.status === 409
          ? 'SSE 游标已经失效，需要重新读取 Task Snapshot。'
          : 'SSE 连接失败，正在尝试恢复任务。'),
      undefined,
      detail?.traceId,
    )
  }
  if (!response.body) {
    throw new ResearchApiError('浏览器未提供可读取的 SSE Response Body。')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const chunk = await reader.read()
    buffer += decoder.decode(chunk.value, { stream: !chunk.done })
    const parsed = parseSseBlocks(buffer)
    buffer = parsed.remainder
    parsed.events.forEach(onEvent)
    if (chunk.done) {
      const final = parseSseBlocks(`${buffer}\n\n`)
      final.events.forEach(onEvent)
      return
    }
  }
}

export function parseSseBlocks(value: string): {
  events: AgentTaskEvent[]
  remainder: string
} {
  const normalized = value.replaceAll('\r\n', '\n')
  const blocks = normalized.split('\n\n')
  const remainder = blocks.pop() ?? ''
  const events: AgentTaskEvent[] = []

  for (const block of blocks) {
    const data = block
      .split('\n')
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trimStart())
      .join('\n')
    if (!data) {
      continue
    }
    const parsed: unknown = JSON.parse(data)
    if (isAgentTaskEvent(parsed)) {
      events.push(parsed)
    }
  }
  return { events, remainder }
}

function isAgentTaskEvent(value: unknown): value is AgentTaskEvent {
  if (!value || typeof value !== 'object') {
    return false
  }
  const candidate = value as Partial<AgentTaskEvent>
  return (
    typeof candidate.taskId === 'string' &&
    typeof candidate.eventId === 'string' &&
    typeof candidate.sequence === 'number' &&
    typeof candidate.type === 'string' &&
    typeof candidate.timestamp === 'string' &&
    typeof candidate.payload === 'object'
  )
}

function apiError(value: unknown, fallback: string): ResearchApiError {
  const detail = errorDetail(value)
  return new ResearchApiError(
    detail?.message ?? fallback,
    detail?.supportedQuery,
    detail?.traceId,
  )
}

async function readResponseError(response: Response) {
  try {
    return errorDetail(await response.json())
  } catch {
    return null
  }
}

function errorDetail(value: unknown): {
  message: string
  supportedQuery?: string
  traceId?: string
} | null {
  if (!value || typeof value !== 'object') {
    return null
  }
  const envelope = value as Record<string, unknown>
  const candidate =
    envelope.detail && typeof envelope.detail === 'object'
      ? (envelope.detail as Record<string, unknown>)
      : envelope
  if (typeof candidate.message !== 'string') {
    return null
  }
  return {
    message: candidate.message,
    supportedQuery:
      typeof candidate.supportedQuery === 'string'
        ? candidate.supportedQuery
        : undefined,
    traceId:
      typeof candidate.traceId === 'string'
        ? candidate.traceId
        : undefined,
  }
}
