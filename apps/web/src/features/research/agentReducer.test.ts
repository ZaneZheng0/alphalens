import { expect, it } from 'vitest'

import type {
  AgentTaskEvent,
  AgentTaskSnapshot,
  AgentToolCall,
} from './agentApi'
import {
  agentStateFromSnapshot,
  reconcileAgentSnapshot,
  reduceAgentEvent,
} from './agentReducer'

it('buffers a sequence gap and drains pending events when the gap arrives', () => {
  const state = agentStateFromSnapshot(snapshot([event(1, 'task.created')]))
  const withGap = reduceAgentEvent(
    state,
    event(3, 'route.selected'),
  )

  expect(withGap.lastSequence).toBe(1)
  expect(withGap.gapDetected).toBe(true)
  expect(withGap.pendingBySequence[3]?.sequence).toBe(3)

  const recovered = reduceAgentEvent(
    withGap,
    event(2, 'task.started'),
  )
  expect(recovered.lastSequence).toBe(3)
  expect(recovered.events.map((item) => item.sequence)).toEqual([
    1, 2, 3,
  ])
  expect(recovered.gapDetected).toBe(false)
})

it('ignores duplicate task sequences and counts them', () => {
  const initial = agentStateFromSnapshot(
    snapshot([event(1, 'task.created'), event(2, 'task.started')]),
  )
  const duplicate = reduceAgentEvent(
    initial,
    event(2, 'task.started'),
  )

  expect(duplicate.events).toHaveLength(2)
  expect(duplicate.lastSequence).toBe(2)
  expect(duplicate.duplicateCount).toBe(1)
})

it('updates one Tool Card from SSE without duplicating the call', () => {
  const pending = toolCall('RUNNING')
  const initial = agentStateFromSnapshot({
    ...snapshot([event(1, 'task.created')]),
    toolCalls: [pending],
  })
  const completed = toolCall('COMPLETED')
  const next = reduceAgentEvent(
    initial,
    event(2, 'tool.completed', {
      tool_call: completed,
    }),
  )

  expect(next.toolCalls).toHaveLength(1)
  expect(next.toolCalls[0].status).toBe('COMPLETED')
  expect(next.toolCalls[0].result).toEqual({
    current_document_id: 'document_nvidia_fy2025_q2_10q',
  })
})

it('hydrates a safely reused checkpoint from tool.reused', () => {
  const initial = agentStateFromSnapshot(
    snapshot([event(1, 'task.retry.created')]),
  )
  const reused = toolCall('COMPLETED')
  const next = reduceAgentEvent(
    initial,
    event(2, 'tool.reused', {
      source_task_id: `task_${'9'.repeat(32)}`,
      tool_call: reused,
    }),
  )

  expect(next.toolCalls).toEqual([reused])
  expect(next.status).toBe('TOOL_RUNNING')
  expect(next.events.at(-1)?.type).toBe('tool.reused')
})

it('replaces a gapped event buffer with the authoritative Task Snapshot', () => {
  const initial = agentStateFromSnapshot(
    snapshot([event(1, 'task.created')]),
  )
  const gapped = reduceAgentEvent(
    initial,
    event(3, 'route.selected'),
  )
  const recoveredSnapshot = snapshot([
    event(1, 'task.created'),
    event(2, 'task.started'),
    event(3, 'route.selected'),
  ])
  const recovered = reconcileAgentSnapshot(
    gapped,
    recoveredSnapshot,
  )

  expect(recovered.lastSequence).toBe(3)
  expect(recovered.events.map((item) => item.sequence)).toEqual([
    1, 2, 3,
  ])
  expect(recovered.pendingBySequence).toEqual({})
  expect(recovered.gapDetected).toBe(false)
})

function event(
  sequence: number,
  type: AgentTaskEvent['type'],
  payload: Record<string, unknown> = {},
): AgentTaskEvent {
  return {
    eventId: `evt_${String(sequence).padStart(24, '0')}`,
    traceId: '1'.repeat(64),
    taskId: `task_${'2'.repeat(32)}`,
    sequence,
    schemaVersion: '1.0',
    type,
    timestamp: '2026-08-03T12:00:00Z',
    payload,
    fingerprint: '3'.repeat(64),
  }
}

function toolCall(
  status: AgentToolCall['status'],
): AgentToolCall {
  return {
    callId: 'call_01_search_documents',
    sequence: 1,
    toolName: 'search_documents',
    status,
    arguments: {
      query: 'As of 2024-08-28 what did NVDA disclose?',
    },
    result:
      status === 'COMPLETED'
        ? {
            current_document_id:
              'document_nvidia_fy2025_q2_10q',
          }
        : null,
    startedAt: '2026-08-03T12:00:00Z',
    completedAt:
      status === 'COMPLETED' ? '2026-08-03T12:00:01Z' : null,
    durationMilliseconds: status === 'COMPLETED' ? 1000 : null,
    retryCount: 0,
    errorCode: null,
    errorMessage: null,
  }
}

function snapshot(events: AgentTaskEvent[]): AgentTaskSnapshot {
  return {
    taskId: `task_${'2'.repeat(32)}`,
    traceId: '1'.repeat(64),
    schemaVersion: '1.0',
    configVersion: 'single-agent-tools-v1',
    configFingerprint: '4'.repeat(64),
    query: 'query',
    mode: 'user',
    operation: 'CREATE',
    parentTaskId: null,
    rootTaskId: `task_${'2'.repeat(32)}`,
    retryFromCallId: null,
    submittedFilters: {
      companyCodes: ['NVDA'],
      eventTypes: [],
      documentTypes: [],
      benchmark: null,
      dateFrom: null,
      dateTo: null,
      asOf: null,
      windowSessions: null,
    },
    queryBundle: null,
    status: 'PLANNING',
    createdAt: '2026-08-03T12:00:00Z',
    startedAt: '2026-08-03T12:00:00Z',
    completedAt: null,
    plan: null,
    toolCalls: [],
    events,
    latestSequence: events.at(-1)?.sequence ?? 1,
    cancellationRequested: false,
    result: null,
    answer: null,
    citations: [],
    validation: null,
    answerRuntime: null,
    error: null,
    capabilityBoundary: {
      singleAgentStateMachineExecuted: true,
      typedToolRegistryExecuted: false,
      controlledRetrievalExecuted: false,
      documentArtifactInspected: false,
      localMarketSnapshotQueried: false,
      queryBundleNormalized: false,
      sqlMarketQueryExecuted: false,
      taskLineageAvailable: false,
      failedStepCheckpointReuse: false,
      deterministicCalculationExecuted: false,
      runtimeNetworkExecuted: false,
      arbitraryCodeExecutionEnabled: false,
      answerProviderExecuted: false,
      citationValidationCompleted: false,
      numericValidationCompleted: false,
      temporalValidationCompleted: false,
      answerGenerated: false,
      unvalidatedAnswerDeltaEmitted: false,
      durableRestartRecovery: false,
      productionApproved: false,
    },
    taskStore: 'process_memory_replay_v1',
    limitations: ['test'],
  }
}
