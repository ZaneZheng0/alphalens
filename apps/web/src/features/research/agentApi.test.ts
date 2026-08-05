import { afterEach, expect, it, vi } from 'vitest'

import {
  createAgentTask,
  DEFAULT_AGENT_FILTERS,
  parseSseBlocks,
} from './agentApi'

afterEach(() => {
  vi.unstubAllGlobals()
})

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

it('submits the query and structured controls in one task request', async () => {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const request = input instanceof Request ? input : new Request(input)
    const body: unknown = await request.clone().json()
    expect(body).toEqual({
      query: 'controlled query',
      filters: DEFAULT_AGENT_FILTERS,
      mode: 'user',
    })
    return new Response(
      JSON.stringify({
        taskId: `task_${'1'.repeat(32)}`,
        status: 'QUEUED',
        snapshotUrl: '/snapshot',
        eventsUrl: '/events',
        idempotencyReused: false,
        operation: 'CREATE',
        parentTaskId: null,
        rootTaskId: `task_${'1'.repeat(32)}`,
        retryFromCallId: null,
      }),
      { status: 201, headers: { 'Content-Type': 'application/json' } },
    )
  })
  vi.stubGlobal('fetch', fetchMock)

  const created = await createAgentTask({
    query: 'controlled query',
    filters: DEFAULT_AGENT_FILTERS,
  })

  expect(created.operation).toBe('CREATE')
  expect(fetchMock).toHaveBeenCalledTimes(1)
})

it('preserves the server Trace ID on task creation errors', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      new Response(
        JSON.stringify({
          detail: {
            code: 'agent_window_filter_out_of_range',
            message: '事件窗口必须在 1-20 个交易日之间。',
            traceId: '2'.repeat(64),
          },
        }),
        { status: 422, headers: { 'Content-Type': 'application/json' } },
      ),
    ),
  )

  await expect(
    createAgentTask({
      query: 'invalid window',
      filters: DEFAULT_AGENT_FILTERS,
    }),
  ).rejects.toMatchObject({
    message: '事件窗口必须在 1-20 个交易日之间。',
    traceId: '2'.repeat(64),
  })
})
