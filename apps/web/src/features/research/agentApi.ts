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
export type ResearchAnswer = NonNullable<AgentTaskSnapshot['answer']>
export type ResolvedAnswerCitation = AgentTaskSnapshot['citations'][number]
export type AnswerValidationReport = NonNullable<
  AgentTaskSnapshot['validation']
>
export type DocumentDetail =
  AlphaLensApiComponents['schemas']['DocumentDetail']

export const DEFAULT_AGENT_QUERY =
  '截至 2024-08-28，NVIDIA 在 FY2025 Q2 10-Q 披露回购后，未来两个交易日相对 SPY 的超额收益是多少？'

export async function createAgentTask(
  query: string,
): Promise<AgentTaskCreatedResponse> {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const result = await apiClient.POST('/api/v1/research/tasks', {
    body: {
      query,
      filters: {
        companyCodes: [],
      },
      mode: 'user',
    },
  })

  if (!result.data || result.data.status !== 'QUEUED') {
    const detail = result.error?.detail
    throw new ResearchApiError(
      detail && 'message' in detail
        ? detail.message
        : 'Agent 任务创建失败，请检查 API 状态。',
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
    throw new ResearchApiError('无法读取 Agent Task Snapshot。')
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
    throw new ResearchApiError('无法读取 Citation 对应的文档身份。')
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
    throw new ResearchApiError('Agent 取消请求失败。')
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
    throw new ResearchApiError(
      response.status === 409
        ? 'SSE 游标已经失效，需要重新读取 Task Snapshot。'
        : 'SSE 连接失败，正在尝试恢复任务。',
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
