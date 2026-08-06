import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  fetchUnifiedBadCases,
  readCsrfCookie,
  UnifiedEvalApiError,
  updateBadCaseNote,
} from './unifiedEvalApi'

afterEach(() => {
  document.cookie = 'alphalens_csrf=; Max-Age=0; Path=/'
  vi.unstubAllGlobals()
})

describe('unifiedEvalApi', () => {
  it('sends bounded filters through the generated Bad Case route', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const request = input instanceof Request ? input : new Request(input)
      const url = new URL(request.url)

      expect(url.pathname).toBe(
        '/api/v1/evaluations/unified/runs/run-1/bad-cases',
      )
      expect(url.searchParams.get('split')).toBe('held_out')
      expect(url.searchParams.get('company_code')).toBe('NVDA')
      expect(url.searchParams.get('failure_code')).toBe('retrieval_failed')
      expect(url.searchParams.has('category')).toBe(false)

      return Promise.resolve(
        jsonResponse({ runId: 'run-1', totalBadCaseCount: 1, filteredCaseCount: 0, cases: [] }),
      )
    })
    vi.stubGlobal('fetch', fetchMock)

    const result = await fetchUnifiedBadCases('run-1', {
      split: 'held_out',
      companyCode: 'NVDA',
      failureCode: 'retrieval_failed',
    })

    expect(result.filteredCaseCount).toBe(0)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('protects note mutations with the explicit CSRF header and row version', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const request = input instanceof Request ? input : new Request(input, init)
      expect(new URL(request.url).pathname).toBe(
        '/api/v1/evaluations/unified/runs/run-1/cases/case-1/note',
      )
      expect(request.method).toBe('PUT')
      expect(request.headers.get('X-CSRF-Token')).toBe('csrf-token')
      expect(await request.json()).toEqual({
        resolutionStatus: 'REVIEWED',
        note: 'Reproduced against the frozen report.',
        expectedRowVersion: 3,
      })

      return jsonResponse({
        runId: 'run-1',
        caseId: 'case-1',
        resolutionStatus: 'REVIEWED',
        note: 'Reproduced against the frozen report.',
        createdAt: '2026-08-05T00:00:00Z',
        updatedAt: '2026-08-05T00:01:00Z',
        rowVersion: 4,
      })
    })
    vi.stubGlobal('fetch', fetchMock)

    const note = await updateBadCaseNote(
      'run-1',
      'case-1',
      {
        resolutionStatus: 'REVIEWED',
        note: 'Reproduced against the frozen report.',
        expectedRowVersion: 3,
      },
      'csrf-token',
    )

    expect(note.rowVersion).toBe(4)
  })

  it('preserves fail-closed server errors and reads the CSRF cookie', async () => {
    document.cookie = 'alphalens_csrf=token%20with%20space; Path=/'
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(
          jsonResponse(
            {
              detail: {
                code: 'unified_eval_report_unavailable',
                message: 'Immutable report is not available.',
              },
            },
            503,
          ),
        ),
      ),
    )

    await expect(fetchUnifiedBadCases('run-1', {})).rejects.toEqual(
      new UnifiedEvalApiError(
        'Immutable report is not available.',
        'unified_eval_report_unavailable',
        503,
      ),
    )
    expect(readCsrfCookie()).toBe('token with space')
  })
})

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}
