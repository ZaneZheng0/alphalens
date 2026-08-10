import {
  createAlphaLensApiClient,
  type AlphaLensApiComponents,
} from '@alphalens/api-client'

export type SessionDetail =
  AlphaLensApiComponents['schemas']['SessionDetail']
export type UnifiedEvalSummaryDetail =
  AlphaLensApiComponents['schemas']['UnifiedEvalSummaryDetail']
export type PerformanceAcceptanceDetail =
  AlphaLensApiComponents['schemas']['PerformanceAcceptanceDetail']
export type SecurityAcceptanceDetail =
  AlphaLensApiComponents['schemas']['SecurityAcceptanceDetail']
export type UnifiedBadCaseListDetail =
  AlphaLensApiComponents['schemas']['UnifiedBadCaseListDetail']
export type UnifiedCaseDetail =
  AlphaLensApiComponents['schemas']['UnifiedCaseDetail']
export type EvalBadCaseNoteDetail =
  AlphaLensApiComponents['schemas']['EvalBadCaseNoteDetail']
export type EvalBadCaseNoteRequest =
  AlphaLensApiComponents['schemas']['EvalBadCaseNoteRequest']

export type UnifiedBadCaseFilters = {
  split?: 'development' | 'held_out' | 'final_test' | 'adversarial'
  category?:
    | 'single_document_fact'
    | 'temporal_version'
    | 'agent_market'
    | 'multimodal'
    | 'abstention_clarification'
    | 'hard_negative_security'
  companyCode?: string
  language?: 'en' | 'zh-CN'
  route?:
    | 'direct_retrieval'
    | 'temporal_rag'
    | 'agent_market'
    | 'selective_multimodal'
    | 'clarification'
    | 'safety_refusal'
  failureCode?: string
}

export class UnifiedEvalApiError extends Error {
  code: string | undefined
  status: number | undefined

  constructor(message: string, code?: string, status?: number) {
    super(message)
    this.name = 'UnifiedEvalApiError'
    this.code = code
    this.status = status
  }
}

export async function fetchSession(): Promise<SessionDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET('/api/v1/auth/session')
  return unwrap(result, '无法读取本地 Guest/Admin 会话。')
}

export async function createAdminSession(
  password: string,
): Promise<SessionDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.POST('/api/v1/auth/admin-session', {
    body: { password },
  })
  return unwrap(result, 'Admin 登录失败。')
}

export async function deleteAdminSession(
  csrfToken: string,
): Promise<SessionDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.DELETE('/api/v1/auth/session', {
    headers: { 'X-CSRF-Token': csrfToken },
  })
  return unwrap(result, 'Admin 会话退出失败。')
}

export async function fetchUnifiedEvalSummary(): Promise<UnifiedEvalSummaryDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET('/api/v1/evaluations/unified/final')
  return unwrap(result, '最终统一评测报告尚未生成或无法验证。')
}

export async function fetchPerformanceAcceptance(): Promise<PerformanceAcceptanceDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET(
    '/api/v1/evaluations/unified/final/performance',
  )
  return unwrap(result, '性能与恢复验收报告尚未生成或无法验证。')
}

export async function fetchSecurityAcceptance(): Promise<SecurityAcceptanceDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET('/api/v1/evaluations/unified/final/security')
  return unwrap(result, '安全验收报告尚未生成或无法验证。')
}

export async function fetchUnifiedBadCases(
  runId: string,
  filters: UnifiedBadCaseFilters,
): Promise<UnifiedBadCaseListDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET(
    '/api/v1/evaluations/unified/runs/{run_id}/bad-cases',
    {
      params: {
        path: { run_id: runId },
        query: {
          split: filters.split,
          category: filters.category,
          company_code: filters.companyCode,
          language: filters.language,
          route: filters.route,
          failure_code: filters.failureCode,
        },
      },
    },
  )
  return unwrap(result, 'Bad Case 列表无法读取。')
}

export async function fetchUnifiedCase(
  runId: string,
  caseId: string,
): Promise<UnifiedCaseDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.GET(
    '/api/v1/evaluations/unified/runs/{run_id}/cases/{case_id}',
    { params: { path: { run_id: runId, case_id: caseId } } },
  )
  return unwrap(result, '统一评测 Case 无法读取。')
}

export async function updateBadCaseNote(
  runId: string,
  caseId: string,
  payload: EvalBadCaseNoteRequest,
  csrfToken: string,
): Promise<EvalBadCaseNoteDetail> {
  const client = createAlphaLensApiClient(window.location.origin)
  const result = await client.PUT(
    '/api/v1/evaluations/unified/runs/{run_id}/cases/{case_id}/note',
    {
      params: { path: { run_id: runId, case_id: caseId } },
      body: payload,
      headers: { 'X-CSRF-Token': csrfToken },
    },
  )
  return unwrap(result, 'Bad Case 备注保存失败。')
}

export function readCsrfCookie(): string | null {
  const prefix = 'alphalens_csrf='
  const value = document.cookie
    .split(';')
    .map((entry) => entry.trim())
    .find((entry) => entry.startsWith(prefix))
  return value ? decodeURIComponent(value.slice(prefix.length)) : null
}

function unwrap<Data>(
  result: { data?: Data; error?: unknown; response: Response },
  fallback: string,
): Data {
  if (result.data !== undefined) {
    return result.data
  }
  const detail = extractDetail(result.error)
  throw new UnifiedEvalApiError(
    detail.message ?? fallback,
    detail.code,
    result.response.status,
  )
}

function extractDetail(error: unknown): {
  code?: string
  message?: string
} {
  if (!error || typeof error !== 'object' || !('detail' in error)) {
    return {}
  }
  const detail = error.detail
  if (!detail || typeof detail !== 'object') {
    return {}
  }
  return {
    code:
      'code' in detail && typeof detail.code === 'string'
        ? detail.code
        : undefined,
    message:
      'message' in detail && typeof detail.message === 'string'
        ? detail.message
        : undefined,
  }
}
