import { afterEach, expect, it, vi } from 'vitest'

import {
  fetchMultimodalFoundation,
  MultimodalApiError,
  runMultimodalQuery,
} from './multimodalApi'

afterEach(() => {
  vi.unstubAllGlobals()
})

it('posts the bounded period, series, and prediction flag', async () => {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const request = input instanceof Request ? input : new Request(input)
    expect(new URL(request.url).pathname).toBe('/api/v1/multimodal/query')
    expect(await request.clone().json()).toEqual({
      query: 'Show the 2024 chart values.',
      requestedPeriod: 'September 2024',
      requestedSeriesKeys: ['apple_inc', 'sp500_index'],
      predictionRequested: false,
    })
    return jsonResponse({ status: 'VERIFIED', traceId: 'trace' })
  })
  vi.stubGlobal('fetch', fetchMock)

  const response = await runMultimodalQuery({
    query: 'Show the 2024 chart values.',
    requestedPeriod: 'September 2024',
    requestedSeriesKeys: ['apple_inc', 'sp500_index'],
    predictionRequested: false,
  })

  expect(response.status).toBe('VERIFIED')
  expect(fetchMock).toHaveBeenCalledTimes(1)
})

it('loads the M20 foundation through the generated contract', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const request = input instanceof Request ? input : new Request(input)
      expect(new URL(request.url).pathname).toBe(
        '/api/v1/evaluations/multimodal/foundation',
      )
      return Promise.resolve(
        jsonResponse({
          status: 'MULTIMODAL_EVIDENCE_FOUNDATION_VALID',
          artifactCount: 3,
        }),
      )
    }),
  )

  const response = await fetchMultimodalFoundation()

  expect(response.artifactCount).toBe(3)
})

it('preserves the server error code for artifact identity drift', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        jsonResponse(
          {
            detail: {
              code: 'multimodal_artifact_identity_drift',
              message: '视觉制品存储元数据与冻结 ArtifactSet 不一致。',
            },
          },
          500,
        ),
      ),
    ),
  )

  await expect(
    runMultimodalQuery({
      query: 'Show the chart.',
      requestedSeriesKeys: [],
      predictionRequested: false,
    }),
  ).rejects.toEqual(
    new MultimodalApiError(
      '视觉制品存储元数据与冻结 ArtifactSet 不一致。',
      'multimodal_artifact_identity_drift',
    ),
  )
})

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}
