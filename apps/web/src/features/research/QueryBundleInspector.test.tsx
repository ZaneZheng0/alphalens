import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'

import type { AgentQueryBundle } from './agentApi'
import { QueryBundleInspector } from './QueryBundleInspector'

afterEach(cleanup)

it('keeps submitted controls separate from the normalized execution bundle', () => {
  render(
    <QueryBundleInspector
      bundle={bundle}
      query="Apple repurchase event return"
      submittedFilters={{
        companyCodes: ['AAPL'],
        dateFrom: null,
        dateTo: null,
        asOf: '2025-05-02',
        eventTypes: ['share_repurchase'],
        documentTypes: [],
        benchmark: null,
        windowSessions: null,
      }}
    />,
  )

  const region = screen.getByRole('region', {
    name: 'Submitted request and normalized QueryBundle',
  })
  const articles = within(region).getAllByRole('article')
  expect(within(articles[0]).getByText('浏览器发送的原始控制值')).toBeInTheDocument()
  expect(within(articles[0]).getAllByText('auto').length).toBeGreaterThan(0)
  expect(within(articles[1]).getByText('服务端最终执行边界')).toBeInTheDocument()
  expect(within(articles[1]).getByText('agentic_mixed')).toBeInTheDocument()
  expect(within(region).getAllByText('default')).toHaveLength(2)
  expect(
    within(region).getByText('Benchmark defaulted from policy.'),
  ).toBeInTheDocument()
})

const bundle: AgentQueryBundle = {
  schemaVersion: '1.0',
  configVersion: 'research-controls-sql-market-v1',
  configFingerprint: '1'.repeat(64),
  fingerprint: '2'.repeat(64),
  rawQuery: 'Apple repurchase event return',
  companyCode: 'AAPL',
  dateFrom: null,
  dateTo: null,
  asOf: '2025-05-02',
  eventTypes: ['share_repurchase'],
  documentTypes: ['10-Q'],
  benchmark: 'SPY',
  windowSessions: 5,
  route: 'agentic_mixed',
  metadataFilter: {
    companyCodes: ['AAPL'],
    publishedFrom: null,
    publishedTo: null,
    asOf: '2025-05-02',
    eventTypes: ['share_repurchase'],
    documentTypes: ['10-Q'],
    applicableDocumentScope:
      'temporal_service_resolved_before_retrieval',
  },
  fieldSources: {
    company_code: 'filter',
    benchmark: 'default',
    window_sessions: 'default',
  },
  warnings: ['Benchmark defaulted from policy.'],
}
