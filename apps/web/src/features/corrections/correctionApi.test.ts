import { afterEach, expect, it, vi } from 'vitest'

import {
  CorrectionApiError,
  fetchCorrectionFoundation,
  runCorrectionQuery,
} from './correctionApi'

afterEach(() => {
  vi.unstubAllGlobals()
})

it('posts the explicit As-Of and audited field to the correction endpoint', async () => {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const request = input instanceof Request ? input : new Request(input)
    expect(new URL(request.url).pathname).toBe(
      '/api/v1/temporal/corrections/query',
    )
    expect(await request.clone().json()).toEqual({
      query: 'TransUnion goodwill impairment',
      asOf: '2024-02-01',
      companyCode: 'TRU',
      reportPeriod: '2023-Q3',
      fieldPath:
        'financials.goodwill_impairment.three_months_ended_2023_09_30',
    })
    return jsonResponse({ status: 'RESOLVED', traceId: 'trace' })
  })
  vi.stubGlobal('fetch', fetchMock)

  const response = await runCorrectionQuery({
    query: 'TransUnion goodwill impairment',
    asOf: '2024-02-01',
    companyCode: 'TRU',
    reportPeriod: '2023-Q3',
    fieldPath:
      'financials.goodwill_impairment.three_months_ended_2023_09_30',
  })

  expect(response.status).toBe('RESOLVED')
  expect(fetchMock).toHaveBeenCalledTimes(1)
})

it('loads the correction foundation through the generated contract', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const request = input instanceof Request ? input : new Request(input)
      expect(new URL(request.url).pathname).toBe(
        '/api/v1/evaluations/corrections/foundation',
      )
      return Promise.resolve(
        jsonResponse({
          status: 'CORRECTION_TEMPORAL_FOUNDATION_VALID',
          documentCount: 3,
        }),
      )
    }),
  )

  const response = await fetchCorrectionFoundation()

  expect(response.documentCount).toBe(3)
})

it('preserves the server error code for unsupported correction scope', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        jsonResponse(
          {
            detail: {
              code: 'correction_company_unsupported',
              message: 'M19 更正查询当前仅支持 TRU / TransUnion。',
            },
          },
          422,
        ),
      ),
    ),
  )

  await expect(
    runCorrectionQuery({
      query: 'Apple goodwill impairment',
      asOf: '2024-02-01',
      companyCode: 'AAPL',
      reportPeriod: '2023-Q3',
      fieldPath:
        'financials.goodwill_impairment.three_months_ended_2023_09_30',
    }),
  ).rejects.toEqual(
    new CorrectionApiError(
      'M19 更正查询当前仅支持 TRU / TransUnion。',
      'correction_company_unsupported',
    ),
  )
})

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}
