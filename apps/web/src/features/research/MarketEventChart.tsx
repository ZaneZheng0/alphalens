import { LineChart } from 'echarts/charts'
import {
  AriaComponent,
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  TooltipComponent,
} from 'echarts/components'
import * as echarts from 'echarts/core'
import { SVGRenderer } from 'echarts/renderers'
import { useEffect, useMemo, useRef, useState } from 'react'

import type {
  MarketEventPoint,
  MarketQueryAudit,
} from './agentApi'

echarts.use([
  AriaComponent,
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  LineChart,
  MarkLineComponent,
  SVGRenderer,
  TooltipComponent,
])

type ChartMode = 'price' | 'cumulative' | 'excess'

interface MarketEventChartProps {
  benchmark: string
  chartRuntime?: MarketChartRuntime
  endDate: string | null | undefined
  marketQuery: MarketQueryAudit | null | undefined
  marketSeries: MarketEventPoint[]
  symbol: string
  windowSessions: number | null | undefined
}

export interface MarketChartRuntime {
  init: (
    element: HTMLElement,
    theme?: string | object | null,
    options?: { renderer?: 'svg' | 'canvas' },
  ) => {
    dispose: () => void
    resize: () => void
    setOption: (option: unknown) => void
  }
}

const MODES: readonly ChartMode[] = ['price', 'cumulative', 'excess']
const MODE_LABELS: Record<ChartMode, string> = {
  price: 'Price',
  cumulative: 'Cumulative return',
  excess: 'Excess return',
}

export function MarketEventChart({
  benchmark,
  chartRuntime,
  endDate,
  marketQuery,
  marketSeries,
  symbol,
  windowSessions,
}: MarketEventChartProps) {
  const chartElement = useRef<HTMLDivElement | null>(null)
  const [mode, setMode] = useState<ChartMode>('excess')
  const [chartError, setChartError] = useState<string | null>(null)
  const terminalPoint = useMemo(
    () => marketSeries.find((point) => point.date === endDate) ?? null,
    [endDate, marketSeries],
  )
  const baseline = marketSeries[0] ?? null
  const firstEventPoint = marketSeries.find(
    (point) => point.phase === 'EVENT_WINDOW',
  )

  useEffect(() => {
    const element = chartElement.current
    if (!element || marketSeries.length === 0) {
      return
    }
    if (
      !chartRuntime &&
      element.clientWidth === 0 &&
      element.clientHeight === 0
    ) {
      return
    }
    let chart: ReturnType<MarketChartRuntime['init']> | null = null
    let disposed = false
    const resize = () => {
      chart?.resize()
    }
    try {
      chart = (chartRuntime ?? echarts).init(element, undefined, {
        renderer: 'svg',
      })
      chart.setOption(
        buildOption({
          benchmark,
          baselineDate: baseline?.date ?? null,
          endDate: endDate ?? null,
          firstEventDate: firstEventPoint?.date ?? null,
          marketSeries,
          mode,
          symbol,
        }),
      )
      window.addEventListener('resize', resize)
    } catch (error) {
      chart?.dispose()
      const message =
        error instanceof Error
          ? error.message
          : 'ECharts 无法渲染当前服务端序列。'
      window.queueMicrotask(() => {
        if (!disposed) {
          setChartError(message)
        }
      })
    }
    return () => {
      disposed = true
      window.removeEventListener('resize', resize)
      chart?.dispose()
    }
  }, [
    baseline?.date,
    benchmark,
    chartRuntime,
    endDate,
    firstEventPoint?.date,
    marketSeries,
    mode,
    symbol,
  ])

  if (marketSeries.length === 0) {
    return (
      <section className="market-event-chart is-empty" aria-label="Market event chart">
        <span>SERVER SERIES UNAVAILABLE</span>
        <strong>当前任务没有可绘制的行情序列</strong>
        <p>答案、Citation 与 PDF Evidence 仍可独立检查。</p>
      </section>
    )
  }

  const description = terminalPoint
    ? `${symbol} 相对 ${benchmark} 的 ${windowSessions ?? '当前'} 日窗口超额收益为 ${formatPercent(terminalPoint.excessReturn)}；图表使用服务端返回序列，浏览器不重新计算权威结果。`
    : '图表使用服务端返回的权威行情序列；当前窗口终点不可用。'

  return (
    <section className="market-event-chart" aria-label="Market event chart">
      <header>
        <div>
          <span>M18 / server-authoritative event oscilloscope</span>
          <strong>
            Filing 发布锚点、事件窗口与基准差异放在同一条时间轴
          </strong>
        </div>
        <code>
          {marketQuery
            ? `${marketQuery.queryTemplateId} · ${marketQuery.auditId.slice(0, 12)}`
            : 'market audit unavailable'}
        </code>
      </header>

      <div className="market-event-chart__toolbar">
        <div role="group" aria-label="Chart metric">
          {MODES.map((candidate) => (
            <button
              aria-pressed={mode === candidate}
              key={candidate}
              onClick={() => {
                setMode(candidate)
              }}
              type="button"
            >
              {MODE_LABELS[candidate]}
            </button>
          ))}
        </div>
        <dl>
          <div>
            <dt>Baseline</dt>
            <dd>{baseline?.date ?? '—'}</dd>
          </div>
          <div>
            <dt>Window end</dt>
            <dd>{endDate ?? '—'}</dd>
          </div>
          <div>
            <dt>Terminal excess</dt>
            <dd>
              {terminalPoint
                ? formatPercent(terminalPoint.excessReturn)
                : '—'}
            </dd>
          </div>
          <div>
            <dt>Authority</dt>
            <dd>server series</dd>
          </div>
        </dl>
      </div>

      <p className="sr-only" id="market-event-chart-description">
        {description}
      </p>
      {chartError ? (
        <div className="market-event-chart__error" role="alert">
          <span>CHART ISOLATED</span>
          <strong>图表渲染失败，但答案与证据没有被阻塞</strong>
          <p>{chartError}</p>
        </div>
      ) : null}
      <div
        aria-describedby="market-event-chart-description"
        aria-label={`${MODE_LABELS[mode]} chart for ${symbol} versus ${benchmark}`}
        className="market-event-chart__canvas"
        data-testid="market-event-chart-canvas"
        onKeyDown={(event) => {
          if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') {
            return
          }
          event.preventDefault()
          const current = MODES.indexOf(mode)
          const direction = event.key === 'ArrowRight' ? 1 : -1
          const next = (current + direction + MODES.length) % MODES.length
          setMode(MODES[next])
        }}
        ref={chartElement}
        role="img"
        tabIndex={0}
      />

      <footer>
        <div>
          <span>SQL safety envelope</span>
          <strong>
            {marketQuery
              ? `${marketQuery.readerRole} · read-only · ${marketQuery.rowsReturned}/${marketQuery.rowLimit} rows`
              : 'No SQL audit attached'}
          </strong>
        </div>
        <div>
          <span>Interaction</span>
          <strong>Tooltip · drag zoom · wheel zoom · ←/→ metric</strong>
        </div>
        <div>
          <span>Calculation boundary</span>
          <strong>Browser displays; server validates</strong>
        </div>
      </footer>

      <details className="market-event-chart__table">
        <summary>查看服务端行情序列</summary>
        <div>
          <table>
            <thead>
              <tr>
                <th>Session</th>
                <th>Date</th>
                <th>Phase</th>
                <th>{symbol}</th>
                <th>{benchmark}</th>
                <th>Excess</th>
              </tr>
            </thead>
            <tbody>
              {marketSeries.map((point) => (
                <tr key={`${point.sessionIndex}-${point.date}`}>
                  <td>{point.sessionIndex}</td>
                  <td>{point.date}</td>
                  <td>{point.phase}</td>
                  <td>{point.symbolAdjustedClose.toFixed(2)}</td>
                  <td>{point.benchmarkAdjustedClose.toFixed(2)}</td>
                  <td>{formatPercent(point.excessReturn)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  )
}

function buildOption({
  benchmark,
  baselineDate,
  endDate,
  firstEventDate,
  marketSeries,
  mode,
  symbol,
}: {
  benchmark: string
  baselineDate: string | null
  endDate: string | null
  firstEventDate: string | null
  marketSeries: MarketEventPoint[]
  mode: ChartMode
  symbol: string
}) {
  const dates = marketSeries.map((point) => point.date)
  const marker = {
    markArea:
      firstEventDate && endDate
        ? {
            silent: true,
            itemStyle: { color: 'rgba(87, 211, 178, 0.11)' },
            data: [[{ xAxis: firstEventDate }, { xAxis: endDate }]],
          }
        : undefined,
    markLine: {
      animation: false,
      label: {
        color: '#16213d',
        fontFamily: 'IBM Plex Mono, monospace',
        fontSize: 10,
      },
      lineStyle: { color: '#f0a04b', type: 'dashed', width: 1.5 },
      symbol: ['none', 'none'],
      data: [
        ...(baselineDate
          ? [{ name: 'Filing / baseline', xAxis: baselineDate }]
          : []),
        ...(endDate && endDate !== baselineDate
          ? [{ name: 'Window end', xAxis: endDate }]
          : []),
      ],
    },
  }

  const commonSeries = {
    animationDuration: 450,
    connectNulls: false,
    emphasis: { focus: 'series' },
    showSymbol: true,
    symbolSize: 6,
    type: 'line' as const,
  }

  const series =
    mode === 'price'
      ? [
          {
            ...commonSeries,
            ...marker,
            data: marketSeries.map((point) => point.symbolAdjustedClose),
            lineStyle: { color: '#6174f3', width: 2.5 },
            itemStyle: { color: '#6174f3' },
            name: `${symbol} adjusted close`,
            yAxisIndex: 0,
          },
          {
            ...commonSeries,
            data: marketSeries.map(
              (point) => point.benchmarkAdjustedClose,
            ),
            lineStyle: { color: '#f0a04b', width: 2 },
            itemStyle: { color: '#f0a04b' },
            name: `${benchmark} adjusted close`,
            yAxisIndex: 1,
          },
        ]
      : mode === 'cumulative'
        ? [
            {
              ...commonSeries,
              ...marker,
              data: marketSeries.map(
                (point) => point.symbolCumulativeReturn * 100,
              ),
              lineStyle: { color: '#6174f3', width: 2.5 },
              itemStyle: { color: '#6174f3' },
              name: `${symbol} cumulative`,
            },
            {
              ...commonSeries,
              data: marketSeries.map(
                (point) => point.benchmarkCumulativeReturn * 100,
              ),
              lineStyle: { color: '#f0a04b', width: 2 },
              itemStyle: { color: '#f0a04b' },
              name: `${benchmark} cumulative`,
            },
          ]
        : [
            {
              ...commonSeries,
              ...marker,
              areaStyle: { color: 'rgba(97, 116, 243, 0.12)' },
              data: marketSeries.map((point) => point.excessReturn * 100),
              lineStyle: { color: '#6174f3', width: 3 },
              itemStyle: {
                borderColor: '#f7f4ec',
                borderWidth: 2,
                color: '#16213d',
              },
              name: `${symbol} excess vs ${benchmark}`,
            },
          ]

  return {
    aria: {
      enabled: true,
      label: {
        description: `${MODE_LABELS[mode]} for ${symbol} versus ${benchmark}, based only on server-authoritative market points.`,
      },
    },
    animation: true,
    backgroundColor: '#f7f4ec',
    color: ['#6174f3', '#f0a04b'],
    dataZoom: [
      { type: 'inside', filterMode: 'none' },
      {
        type: 'slider',
        bottom: 12,
        borderColor: '#c9c8c2',
        brushSelect: false,
        dataBackground: {
          areaStyle: { color: 'rgba(97, 116, 243, 0.18)' },
          lineStyle: { color: '#6174f3' },
        },
        fillerColor: 'rgba(87, 211, 178, 0.16)',
        height: 22,
        moveHandleSize: 6,
        selectedDataBackground: {
          areaStyle: { color: 'rgba(87, 211, 178, 0.24)' },
          lineStyle: { color: '#2f8872' },
        },
      },
    ],
    grid: {
      bottom: 78,
      left: 58,
      right: mode === 'price' ? 58 : 28,
      top: 62,
    },
    legend: {
      left: 18,
      textStyle: {
        color: '#3c4354',
        fontFamily: 'IBM Plex Mono, monospace',
        fontSize: 10,
      },
      top: 18,
    },
    series,
    tooltip: {
      appendToBody: true,
      axisPointer: { type: 'cross' },
      backgroundColor: '#11182d',
      borderColor: '#6174f3',
      borderWidth: 1,
      textStyle: {
        color: '#f7f4ec',
        fontFamily: 'IBM Plex Mono, monospace',
        fontSize: 11,
      },
      trigger: 'axis',
    },
    xAxis: {
      axisLabel: {
        color: '#697084',
        fontFamily: 'IBM Plex Mono, monospace',
        fontSize: 10,
        hideOverlap: true,
      },
      axisLine: { lineStyle: { color: '#aeb1b9' } },
      boundaryGap: false,
      data: dates,
      type: 'category',
    },
    yAxis:
      mode === 'price'
        ? [
            {
              axisLabel: { color: '#6174f3' },
              name: symbol,
              nameTextStyle: { color: '#6174f3' },
              scale: true,
              splitLine: { lineStyle: { color: '#e3e0d8' } },
              type: 'value',
            },
            {
              axisLabel: { color: '#bf7530' },
              name: benchmark,
              nameTextStyle: { color: '#bf7530' },
              scale: true,
              splitLine: { show: false },
              type: 'value',
            },
          ]
        : {
            axisLabel: {
              color: '#697084',
              formatter: '{value}%',
            },
            axisLine: { show: false },
            splitLine: { lineStyle: { color: '#e3e0d8' } },
            type: 'value',
          },
  }
}

function formatPercent(value: number) {
  return `${(value * 100).toFixed(2)}%`
}
