import { afterEach, expect, it, vi } from 'vitest'

import {
  fetchFinalCorpusFoundation,
  fetchFinalEvaluationFoundation,
  FinalFoundationApiError,
} from './finalFoundationApi'

afterEach(() => {
  vi.unstubAllGlobals()
})

it('loads both immutable M21 foundation ledgers through generated routes', async () => {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const request = input instanceof Request ? input : new Request(input)
    const pathname = new URL(request.url).pathname
    if (pathname === '/api/v1/corpora/final/foundation') {
      return Promise.resolve(jsonResponse({ status: 'FINAL_CORPUS_READY' }))
    }
    expect(pathname).toBe('/api/v1/evaluations/final/foundation')
    return Promise.resolve(jsonResponse({ status: 'FINAL_EVALUATION_DATA_READY' }))
  })
  vi.stubGlobal('fetch', fetchMock)

  const corpus = await fetchFinalCorpusFoundation()
  const evaluation = await fetchFinalEvaluationFoundation()

  expect(corpus.status).toBe('FINAL_CORPUS_READY')
  expect(evaluation.status).toBe('FINAL_EVALUATION_DATA_READY')
  expect(fetchMock).toHaveBeenCalledTimes(2)
})

it('preserves the server error code when the live final index drifts', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        jsonResponse(
          {
            detail: {
              code: 'final_foundation_live_state_drift',
              message: '最终索引实时状态与冻结报告不一致。',
            },
          },
          500,
        ),
      ),
    ),
  )

  await expect(fetchFinalCorpusFoundation()).rejects.toEqual(
    new FinalFoundationApiError(
      '最终索引实时状态与冻结报告不一致。',
      'final_foundation_live_state_drift',
    ),
  )
})

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}
