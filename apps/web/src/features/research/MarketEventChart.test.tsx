import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import type {
  MarketEventPoint,
  MarketQueryAudit,
} from './agentApi'
import {
  type MarketChartRuntime,
  MarketEventChart,
} from './MarketEventChart'

afterEach(cleanup)

it('switches chart modes while preserving the server terminal point', async () => {
  const setOption = vi.fn()
  const runtime: MarketChartRuntime = {
    init: vi.fn(() => ({
      dispose: vi.fn(),
      resize: vi.fn(),
      setOption,
    })),
  }
  renderChart(runtime)

  await waitFor(() => {
    expect(setOption).toHaveBeenCalled()
  })
  expect(screen.getAllByText('-5.93%').length).toBeGreaterThan(0)
  expect(
    screen.getByRole('button', { name: 'Excess return' }),
  ).toHaveAttribute('aria-pressed', 'true')

  fireEvent.click(screen.getByRole('button', { name: 'Price' }))
  expect(screen.getByRole('button', { name: 'Price' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )

  fireEvent.keyDown(screen.getByRole('img'), { key: 'ArrowRight' })
  expect(
    screen.getByRole('button', { name: 'Cumulative return' }),
  ).toHaveAttribute('aria-pressed', 'true')
})

it('isolates an ECharts failure without hiding server data', async () => {
  const runtime: MarketChartRuntime = {
    init: () => {
      throw new Error('synthetic chart failure')
    },
  }
  renderChart(runtime)

  expect(
    await screen.findByText('图表渲染失败，但答案与证据没有被阻塞'),
  ).toBeInTheDocument()
  expect(screen.getByText('synthetic chart failure')).toBeInTheDocument()
  expect(screen.getAllByText('-5.93%').length).toBeGreaterThan(0)
  expect(
    screen.getByText(/aligned_adjusted_close_window_v1/),
  ).toBeInTheDocument()
})

function renderChart(chartRuntime: MarketChartRuntime) {
  return render(
    <MarketEventChart
      benchmark="SPY"
      chartRuntime={chartRuntime}
      endDate="2024-08-30"
      marketQuery={marketQuery}
      marketSeries={marketSeries}
      symbol="NVDA"
      windowSessions={2}
    />,
  )
}

const marketSeries: MarketEventPoint[] = [
  {
    sessionIndex: 0,
    date: '2024-08-28',
    phase: 'BASELINE',
    symbolAdjustedClose: 125.4,
    benchmarkAdjustedClose: 545.39,
    symbolCumulativeReturn: 0,
    benchmarkCumulativeReturn: 0,
    excessReturn: 0,
  },
  {
    sessionIndex: 1,
    date: '2024-08-29',
    phase: 'EVENT_WINDOW',
    symbolAdjustedClose: 117.4,
    benchmarkAdjustedClose: 545.44,
    symbolCumulativeReturn: -0.06385,
    benchmarkCumulativeReturn: 0.00009,
    excessReturn: -0.06394,
  },
  {
    sessionIndex: 2,
    date: '2024-08-30',
    phase: 'EVENT_WINDOW',
    symbolAdjustedClose: 119.17,
    benchmarkAdjustedClose: 550.64,
    symbolCumulativeReturn: -0.0496775472,
    benchmarkCumulativeReturn: 0.0096364569,
    excessReturn: -0.0593140041,
  },
]

const marketQuery: MarketQueryAudit = {
  auditId: `mqa_${'1'.repeat(32)}`,
  queryTemplateId: 'aligned_adjusted_close_window_v1',
  parameterFingerprint: '2'.repeat(64),
  readerRole: 'alphalens_market_reader',
  transactionReadOnly: true,
  statementTimeoutMilliseconds: 1500,
  rowLimit: 64,
  rowsReturned: 3,
  durationMilliseconds: 4.5,
  retryCount: 0,
}
