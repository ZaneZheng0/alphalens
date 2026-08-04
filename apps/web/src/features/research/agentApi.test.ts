import { expect, it } from 'vitest'

import { parseSseBlocks } from './agentApi'

it('parses complete SSE events and retains an incomplete trailing block', () => {
  const first = JSON.stringify({
    eventId: `evt_${'1'.repeat(24)}`,
    traceId: '2'.repeat(64),
    taskId: `task_${'3'.repeat(32)}`,
    sequence: 1,
    schemaVersion: '1.0',
    type: 'task.created',
    timestamp: '2026-08-03T12:00:00Z',
    payload: { status: 'QUEUED' },
    fingerprint: '4'.repeat(64),
  })
  const second = JSON.stringify({
    eventId: `evt_${'5'.repeat(24)}`,
    traceId: '2'.repeat(64),
    taskId: `task_${'3'.repeat(32)}`,
    sequence: 2,
    schemaVersion: '1.0',
    type: 'task.started',
    timestamp: '2026-08-03T12:00:01Z',
    payload: { status: 'PLANNING' },
    fingerprint: '6'.repeat(64),
  })
  const parsed = parseSseBlocks(
    `retry: 1000\n\nid: one\nevent: task.created\ndata: ${first}\n\n: heartbeat\n\nid: two\ndata: ${second.slice(0, 50)}`,
  )

  expect(parsed.events).toHaveLength(1)
  expect(parsed.events[0].sequence).toBe(1)
  expect(parsed.remainder).toContain(second.slice(0, 50))
})
