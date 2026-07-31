import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from './App'
import { queryClient } from './app/queryClient'
import {
  SUPPORTED_RESEARCH_QUERY,
  type ResearchTaskSnapshot,
} from './features/research/researchApi'
import { useResearchWorkspaceStore } from './features/research/researchStore'

const citation = {
  citationId: 'citation_apple_2024_10k_p22',
  claimId: 'claim_buyback_authorization',
  evidenceId: 'E1',
  documentId: 'document_apple_2024_10k',
  blockId: 'block_document_apple_2024_10k_p0022_b0027',
  pageNumber: 22,
  pageLabel: '19',
  quote:
    'the Company was authorized by the Board to purchase up to $110 billion of the Company’s common stock',
}

const documentParse = {
  documentId: 'document_apple_2024_10k',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  sourceAvailable: true,
  artifactAvailable: true,
  status: 'PARSED',
  parser: {
    name: 'PyMuPDF',
    version: '1.28.0',
    configVersion: 'pymupdf-v1',
    fingerprint:
      'e2898aa120915dfc70605018c2a1f2312ea5a3bfc5ba81e398b06169de57c4e5',
  },
  coordinateSystem: 'normalized_top_left',
  documentIrHash:
    'sha256:27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d',
  pageCount: 121,
  textBlockCount: 2139,
  imageBlockCount: 0,
  lowTextPageCount: 0,
  failedPageCount: 0,
  invalidBboxCount: 0,
  parseQuality: 1,
  semanticAccuracyEvaluated: false,
} as const

const documentChunks = {
  documentId: 'document_apple_2024_10k',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  sourceAvailable: true,
  parseAvailable: true,
  artifactAvailable: true,
  status: 'CHUNKED',
  chunking: {
    configVersion: 'parent-child-v1',
    fingerprint:
      '31e07fd44cc95818b6d90100b3a3a89e20cfbe42f0824de647aa649758a7d7e8',
    strategy: 'structure_aware_parent_child',
    tokenizerName: 'unicode-budget',
    tokenizerVersion: '1.0',
    exactModelTokens: false,
    contextPrefixVersion: 'v1',
  },
  documentIrHash:
    'sha256:27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d',
  chunkSetHash:
    'sha256:bfc5b1219385a701b87dea23fe32328e3e2d4988d869eeba91d1f7268f73511c',
  sourceTextBlockCount: 2139,
  includedTextBlockCount: 2082,
  excludedBoilerplateBlockCount: 57,
  parentCount: 238,
  childCount: 394,
  maximumChildUnits: 698,
  maximumContextualizedChildUnits: 751,
  forcedOverlapChildCount: 0,
  representedSourceCharacterRatio: 1,
} as const

const document = {
  documentId: 'document_apple_2024_10k',
  companyCode: 'AAPL',
  companyName: 'Apple Inc.',
  title: 'Apple Inc. 2024 Form 10-K',
  documentType: '10-K',
  publishedDate: '2024-11-01',
  sourceName: 'Apple Investor Relations',
  sourceUrl: 'https://example.com/apple-2024-10k.pdf',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  contentUrl: '/api/v1/documents/document_apple_2024_10k/content',
  contentAvailable: true,
}

const snapshot: ResearchTaskSnapshot = {
  taskId: 'task_fixture_apple_2024_buyback',
  traceId: 'trace_fixture_apple_2024_buyback',
  schemaVersion: '1.0',
  query: SUPPORTED_RESEARCH_QUERY,
  route: 'fixture',
  status: 'COMPLETED',
  answer: {
    status: 'ANSWERABLE',
    summary:
      '苹果在 2024 年 5 月宣布新的股票回购计划，董事会授权的回购上限为 1,100 亿美元。',
    claims: [
      {
        claimId: 'claim_buyback_authorization',
        text: '该新增股票回购计划的董事会授权上限为 1,100 亿美元。',
        evidenceIds: ['E1'],
        supportStatus: 'SUPPORTED',
      },
    ],
    calculations: [],
    assumptions: [
      '回答中的金额表示董事会授权上限，不等同于公司已经完成的实际回购金额。',
    ],
    conflicts: [],
    limitations: [
      '当前研究回答仍使用固定公开文档 Fixture，没有执行实时检索、版本判断或模型生成。',
    ],
  },
  citations: [citation],
  documents: [document],
  execution: {
    mode: 'deterministic_fixture',
    retrievalPerformed: false,
    modelCalled: false,
    citationResolution: 'server_fixture',
  },
  trace: [
    {
      sequence: 1,
      code: 'request.validated',
      label: '请求边界已验证',
      detail: '固定问题已验证。',
      status: 'COMPLETED',
    },
  ],
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function getRequestDetails(
  input: RequestInfo | URL,
): { pathname: string } {
  const requestUrl =
    typeof input === 'string'
      ? input
      : input instanceof URL
        ? input.toString()
        : input.url

  return {
    pathname: new URL(requestUrl, 'http://localhost').pathname,
  }
}

describe('AlphaLens M4 research workbench', () => {
  let rejectResearchRequest = false

  beforeEach(() => {
    rejectResearchRequest = false
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (input: RequestInfo | URL) => {
          const request = getRequestDetails(input)

          if (request.pathname === '/api/v1/health/live') {
            return Promise.resolve(
              jsonResponse({
                status: 'ok',
                service: 'api',
                environment: 'test',
              }),
            )
          }

          if (request.pathname === '/api/v1/research/tasks') {
            if (rejectResearchRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'fixture_query_not_supported',
                      message: '当前 Fixture 只支持界面中提供的固定研究问题。',
                      supportedQuery: SUPPORTED_RESEARCH_QUERY,
                    },
                  },
                  422,
                ),
              )
            }

            return Promise.resolve(
              jsonResponse(
                {
                  taskId: snapshot.taskId,
                  status: 'COMPLETED',
                  snapshotUrl: `/api/v1/research/tasks/${snapshot.taskId}`,
                  eventsUrl: null,
                },
                201,
              ),
            )
          }

          if (
            request.pathname ===
            `/api/v1/research/tasks/${snapshot.taskId}`
          ) {
            return Promise.resolve(jsonResponse(snapshot))
          }

          if (
            request.pathname ===
            `/api/v1/citations/${citation.citationId}`
          ) {
            return Promise.resolve(jsonResponse({ citation, document }))
          }

          if (
            request.pathname ===
            `/api/v1/documents/${document.documentId}/parse`
          ) {
            return Promise.resolve(jsonResponse(documentParse))
          }

          if (
            request.pathname ===
            `/api/v1/documents/${document.documentId}/chunks`
          ) {
            return Promise.resolve(jsonResponse(documentChunks))
          }

          return Promise.resolve(jsonResponse({ detail: 'not found' }, 404))
        },
      ),
    )
  })

  afterEach(() => {
    cleanup()
    queryClient.clear()
    useResearchWorkspaceStore.getState().resetSelection()
    vi.unstubAllGlobals()
  })

  it('runs the fixture and connects a claim to server citation metadata', async () => {
    render(<App />)

    expect(
      screen.getByRole('heading', { name: /一条结论/ }),
    ).toBeInTheDocument()
    expect(screen.getByText(/No retrieval/)).toBeInTheDocument()
    expect(await screen.findByText(/API 已连接/)).toBeInTheDocument()

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByRole('heading', {
        name: /董事会授权的回购上限为 1,100 亿美元/,
      }),
    ).toBeInTheDocument()
    expect(screen.getByText(/Retrieval:\s*not performed/)).toBeInTheDocument()
    expect(
      await screen.findByText(/authorized by the Board to purchase/),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /打开 AlphaLens 快照/ }),
    ).toHaveAttribute('href', document.contentUrl)
    expect(screen.getByRole('link', { name: /打开官方原文/ })).toHaveAttribute(
      'href',
      document.sourceUrl,
    )
    expect(screen.getByText('VALIDATED')).toBeInTheDocument()
    expect(await screen.findByText('PARSED')).toBeInTheDocument()
    expect(screen.getByText('PyMuPDF 1.28.0')).toBeInTheDocument()
    expect(screen.getByText('2,139')).toBeInTheDocument()
    expect(screen.getByText('normalized_top_left')).toBeInTheDocument()
    expect(await screen.findByText('CHUNKED')).toBeInTheDocument()
    expect(screen.getByText('238')).toBeInTheDocument()
    expect(screen.getByText('394')).toBeInTheDocument()
    expect(screen.getByText('parent-child-v1')).toBeInTheDocument()
    expect(
      screen.getByText(/Budget units, not model tokens/),
    ).toBeInTheDocument()
  })

  it('explains the fixture boundary and restores the supported question', async () => {
    rejectResearchRequest = true
    render(<App />)

    const queryInput = screen.getByLabelText('研究问题')
    fireEvent.change(queryInput, {
      target: { value: '请分析微软最近的回购计划。' },
    })
    const queryForm = queryInput.closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByText('当前 Fixture 只支持界面中提供的固定研究问题。'),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '恢复支持的问题' }))

    expect(queryInput).toHaveValue(SUPPORTED_RESEARCH_QUERY)
  })
})
