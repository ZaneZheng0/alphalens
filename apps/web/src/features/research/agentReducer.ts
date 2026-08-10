import type {
  AgentTaskEvent,
  AgentTaskSnapshot,
  AgentTaskStatus,
  AgentToolCall,
} from './agentApi'

export type AgentConnectionStatus =
  | 'idle'
  | 'connecting'
  | 'live'
  | 'reconnecting'
  | 'closed'
  | 'failed'

export interface AgentEventState {
  taskId: string
  status: AgentTaskStatus
  events: AgentTaskEvent[]
  toolCalls: AgentToolCall[]
  lastSequence: number
  pendingBySequence: Record<number, AgentTaskEvent>
  duplicateCount: number
  gapDetected: boolean
  connection: AgentConnectionStatus
}

export function agentStateFromSnapshot(
  snapshot: AgentTaskSnapshot,
): AgentEventState {
  const sortedEvents = [...snapshot.events].sort(
    (left, right) => left.sequence - right.sequence,
  )
  return {
    taskId: snapshot.taskId,
    status: snapshot.status,
    events: sortedEvents,
    toolCalls: [...snapshot.toolCalls],
    lastSequence: snapshot.latestSequence,
    pendingBySequence: {},
    duplicateCount: 0,
    gapDetected: false,
    connection: isTerminal(snapshot.status) ? 'closed' : 'connecting',
  }
}

export function reduceAgentEvent(
  state: AgentEventState,
  event: AgentTaskEvent,
): AgentEventState {
  if (event.taskId !== state.taskId) {
    return state
  }
  if (
    event.sequence <= state.lastSequence ||
    state.pendingBySequence[event.sequence]
  ) {
    return {
      ...state,
      duplicateCount: state.duplicateCount + 1,
    }
  }
  if (event.sequence > state.lastSequence + 1) {
    return {
      ...state,
      pendingBySequence: {
        ...state.pendingBySequence,
        [event.sequence]: event,
      },
      gapDetected: true,
      connection: 'reconnecting',
    }
  }

  let next = applyContiguousEvent(state, event)
  while (next.pendingBySequence[next.lastSequence + 1]) {
    const pending = next.pendingBySequence[next.lastSequence + 1]
    const remaining = { ...next.pendingBySequence }
    delete remaining[pending.sequence]
    next = applyContiguousEvent(
      {
        ...next,
        pendingBySequence: remaining,
      },
      pending,
    )
  }
  return {
    ...next,
    gapDetected: Object.keys(next.pendingBySequence).length > 0,
  }
}

export function setAgentConnection(
  state: AgentEventState,
  connection: AgentConnectionStatus,
): AgentEventState {
  return { ...state, connection }
}

export function reconcileAgentSnapshot(
  state: AgentEventState | null,
  snapshot: AgentTaskSnapshot,
): AgentEventState {
  if (
    state === null ||
    state.taskId !== snapshot.taskId ||
    state.gapDetected ||
    snapshot.latestSequence > state.lastSequence
  ) {
    const recovered = agentStateFromSnapshot(snapshot)
    return {
      ...recovered,
      duplicateCount:
        state?.taskId === snapshot.taskId ? state.duplicateCount : 0,
    }
  }
  return state
}

function applyContiguousEvent(
  state: AgentEventState,
  event: AgentTaskEvent,
): AgentEventState {
  const toolCall = toolCallFromEvent(event)
  const toolCalls = toolCall
    ? upsertToolCall(state.toolCalls, toolCall)
    : state.toolCalls
  const status = statusFromEvent(event, state.status)
  return {
    ...state,
    status,
    events: [...state.events, event],
    toolCalls,
    lastSequence: event.sequence,
    connection: isTerminal(status) ? 'closed' : 'live',
  }
}

function toolCallFromEvent(
  event: AgentTaskEvent,
): AgentToolCall | null {
  if (
    event.type !== 'tool.started' &&
    event.type !== 'tool.reused' &&
    event.type !== 'tool.completed' &&
    event.type !== 'tool.failed'
  ) {
    return null
  }
  const value = event.payload.tool_call
  if (!value || typeof value !== 'object') {
    return null
  }
  const call = value as Partial<AgentToolCall>
  if (
    typeof call.callId !== 'string' ||
    typeof call.toolName !== 'string' ||
    typeof call.status !== 'string'
  ) {
    return null
  }
  return value as AgentToolCall
}

function upsertToolCall(
  calls: AgentToolCall[],
  next: AgentToolCall,
): AgentToolCall[] {
  const existingIndex = calls.findIndex(
    (call) => call.callId === next.callId,
  )
  if (existingIndex < 0) {
    return [...calls, next].sort(
      (left, right) => left.sequence - right.sequence,
    )
  }
  const result = [...calls]
  result[existingIndex] = next
  return result
}

function statusFromEvent(
  event: AgentTaskEvent,
  fallback: AgentTaskStatus,
): AgentTaskStatus {
  switch (event.type) {
    case 'task.created':
    case 'task.rerun.created':
    case 'task.retry.created':
      return 'QUEUED'
    case 'task.started':
    case 'route.selected':
      return 'PLANNING'
    case 'retrieval.started':
    case 'retrieval.completed':
      return 'RETRIEVING'
    case 'tool.started':
    case 'tool.reused':
    case 'tool.completed':
    case 'tool.failed':
      return 'TOOL_RUNNING'
    case 'context.assembled':
      return 'ASSEMBLING_CONTEXT'
    case 'generation.started':
      return 'GENERATING'
    case 'validation.completed':
    case 'citation.resolved':
      return 'VALIDATING'
    case 'answer.completed':
      return 'COMPLETED'
    case 'task.failed':
      return 'FAILED'
    case 'task.cancelled':
      return 'CANCELLED'
    case 'task.completed': {
      const status = event.payload.status
      return status === 'PARTIAL' ? 'PARTIAL' : 'COMPLETED'
    }
    default:
      return fallback
  }
}

export function isTerminal(status: AgentTaskStatus) {
  return (
    status === 'COMPLETED' ||
    status === 'PARTIAL' ||
    status === 'FAILED' ||
    status === 'CANCELLED'
  )
}
