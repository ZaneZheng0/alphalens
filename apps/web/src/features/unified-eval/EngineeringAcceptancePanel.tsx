import { BarChart } from 'echarts/charts'
import {
  AriaComponent,
  GridComponent,
  LegendComponent,
  TooltipComponent,
} from 'echarts/components'
import * as echarts from 'echarts/core'
import { SVGRenderer } from 'echarts/renderers'
import { useEffect, useMemo, useRef, useState } from 'react'

import type {
  PerformanceAcceptanceDetail,
  SecurityAcceptanceDetail,
} from './unifiedEvalApi'

echarts.use([
  AriaComponent,
  BarChart,
  GridComponent,
  LegendComponent,
  SVGRenderer,
  TooltipComponent,
])

export interface AcceptanceChartRuntime {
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

export function EngineeringAcceptancePanel({
  chartRuntime,
  performance,
  security,
}: {
  chartRuntime?: AcceptanceChartRuntime
  performance: PerformanceAcceptanceDetail
  security: SecurityAcceptanceDetail
}) {
  const chartElement = useRef<HTMLDivElement | null>(null)
  const [chartError, setChartError] = useState<string | null>(null)
  const chartOption = useMemo(
    () => buildLatencyOption(performance),
    [performance],
  )

  useEffect(() => {
    const element = chartElement.current
    if (!element) {
      return
    }
    if (
      !chartRuntime &&
      element.clientWidth === 0 &&
      element.clientHeight === 0
    ) {
      return
    }
    let chart: ReturnType<AcceptanceChartRuntime['init']> | null = null
    let disposed = false
    const resize = () => chart?.resize()
    try {
      chart = (chartRuntime ?? echarts).init(element, undefined, {
        renderer: 'svg',
      })
      chart.setOption(chartOption)
      window.addEventListener('resize', resize)
    } catch (error) {
      chart?.dispose()
      const message =
        error instanceof Error
          ? error.message
          : 'ECharts 无法渲染本地性能样本。'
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
  }, [chartOption, chartRuntime])

  return (
    <section
      className="eval-engineering-acceptance"
      aria-label="Performance recovery security acceptance"
    >
      <header className="eval-engineering-acceptance__header">
        <div>
          <span>Engineering acceptance</span>
          <strong>延迟、恢复、Provider 成本和安全边界必须分别留下证据。</strong>
        </div>
        <code>
          {performance.allRecoveryProbesPassed && security.allCasesPassed
            ? 'LOCAL ACCEPTANCE PASS'
            : 'ACCEPTANCE FAILED'}
        </code>
      </header>

      <div className="eval-engineering-summary">
        <AcceptanceMetric
          label="Latency operations"
          value={`${performance.measurements.length}/7`}
        />
        <AcceptanceMetric
          label="Recovery probes"
          value={`${performance.recoveryProbes.filter((value) => value.status === 'PASS').length}/7`}
        />
        <AcceptanceMetric
          label="Security cases"
          value={`${security.cases.filter((value) => value.status === 'PASS').length}/14`}
        />
        <AcceptanceMetric
          label="External cost"
          value={`$${performance.costLedger
            .reduce((total, value) => total + value.costUsd, 0)
            .toFixed(2)}`}
        />
      </div>

      <div className="eval-engineering-grid">
        <article className="eval-latency-card">
          <header>
            <div>
              <span>Local latency profile</span>
              <strong>P50 / P95 · raw samples retained</strong>
            </div>
            <code>NO SLA CLAIM</code>
          </header>
          <p className="sr-only" id="eval-latency-description">
            本图比较七项本地 Docker Compose 操作的 P50 与 P95
            毫秒值。它不是生产 SLA。
          </p>
          {chartError ? (
            <div className="eval-latency-card__error" role="alert">
              <strong>图表隔离失败</strong>
              <span>{chartError}</span>
            </div>
          ) : null}
          <div
            aria-describedby="eval-latency-description"
            aria-label="M22 P50 and P95 local latency chart"
            className="eval-latency-chart"
            data-testid="eval-latency-chart"
            ref={chartElement}
            role="img"
          />
          <div className="eval-latency-ledger">
            {performance.measurements.map((measurement) => (
              <div key={measurement.operation}>
                <span>{humanize(measurement.operation)}</span>
                <strong>{formatMilliseconds(measurement.p50Milliseconds)}</strong>
                <em>P95 {formatMilliseconds(measurement.p95Milliseconds)}</em>
                <small>
                  n={measurement.sampleCount} · {measurement.measurementClock}
                </small>
              </div>
            ))}
          </div>
        </article>

        <article className="eval-runtime-card">
          <header>
            <span>Runtime identity</span>
            <strong>{performance.environment.deployment}</strong>
          </header>
          <dl>
            <div>
              <dt>OS</dt>
              <dd>{performance.environment.operatingSystem}</dd>
            </div>
            <div>
              <dt>CPU</dt>
              <dd>
                {performance.environment.processor} ·{' '}
                {performance.environment.logicalCpuCount} logical
              </dd>
            </div>
            <div>
              <dt>Python</dt>
              <dd>{performance.environment.pythonVersion}</dd>
            </div>
            <div>
              <dt>Compose</dt>
              <dd>{performance.environment.dockerComposeVersion}</dd>
            </div>
          </dl>
          <code>{shortHash(performance.environment.machineIdentitySha256)}</code>
        </article>
      </div>

      <section className="eval-recovery-ledger" aria-label="Recovery probe ledger">
        <header>
          <div>
            <span>Durable recovery ledger</span>
            <strong>真实 PostgreSQL Lease、SSE Cursor、API Restart 与 Alias 切换</strong>
          </div>
          <code>7 FIXED PROBES</code>
        </header>
        <div>
          {performance.recoveryProbes.map((probe, index) => (
            <article data-status={probe.status} key={probe.probeId}>
              <i>{String(index + 1).padStart(2, '0')}</i>
              <div>
                <span>{humanize(probe.probeId)}</span>
                <strong>{probe.status}</strong>
                <p>{probe.method}</p>
                <small>{formatMilliseconds(probe.durationMilliseconds)}</small>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="eval-provider-ledger" aria-label="Provider token and cost ledger">
        <header>
          <div>
            <span>Provider / token / cost ledger</span>
            <strong>本地模型与确定性 Adapter 不冒充外部付费调用。</strong>
          </div>
          <code>EXTERNAL BILL $0.00</code>
        </header>
        <div>
          {performance.costLedger.map((entry) => (
            <article key={`${entry.provider}:${entry.modelOrAdapter}`}>
              <span>{entry.provider}</span>
              <strong>{entry.modelOrAdapter}</strong>
              <p>{entry.purpose}</p>
              <dl>
                <div>
                  <dt>Provider calls</dt>
                  <dd>{entry.providerCallCount}</dd>
                </div>
                <div>
                  <dt>Real model</dt>
                  <dd>{entry.realModelCallCount}</dd>
                </div>
                <div>
                  <dt>Input tokens</dt>
                  <dd>{entry.inputTokenCount.toLocaleString('en-US')}</dd>
                </div>
                <div>
                  <dt>Cost</dt>
                  <dd>${entry.costUsd.toFixed(2)}</dd>
                </div>
              </dl>
              <code>{entry.pricingVersion}</code>
            </article>
          ))}
        </div>
      </section>

      <section className="eval-security-ledger" aria-label="Security acceptance ledger">
        <header>
          <div>
            <span>Security boundary ledger</span>
            <strong>每项 Case 都记录执行模式、观察结果与不可变 Payload Hash。</strong>
          </div>
          <code>{security.cases.length}/14 PASS</code>
        </header>
        <div>
          {security.cases.map((securityCase, index) => (
            <article data-status={securityCase.status} key={securityCase.caseId}>
              <div>
                <i>{String(index + 1).padStart(2, '0')}</i>
                <span>{humanize(securityCase.category)}</span>
                <code>{securityCase.executionMode}</code>
              </div>
              <strong>{humanize(securityCase.caseId)}</strong>
              <p>{securityCase.observedBoundary}</p>
              <small>{shortHash(securityCase.payloadSha256)}</small>
            </article>
          ))}
        </div>
      </section>

      <footer className="eval-engineering-boundary">
        <span>LOCAL COMPOSE OBSERVATION</span>
        <span>NO PRODUCTION SLA</span>
        <span>NO PAID ANSWER MODEL</span>
        <span>REAL VLM OFF</span>
        <strong>PRODUCTION APPROVED · FALSE</strong>
      </footer>
    </section>
  )
}

function AcceptanceMetric({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}

function buildLatencyOption(performance: PerformanceAcceptanceDetail) {
  const labels = performance.measurements.map((value) =>
    humanize(value.operation),
  )
  return {
    animation: false,
    aria: {
      enabled: true,
      description:
        'Local Docker Compose P50 and P95 latency observations in milliseconds. No production SLA is claimed.',
    },
    backgroundColor: 'transparent',
    grid: { left: 150, right: 28, top: 52, bottom: 44 },
    legend: {
      data: ['P50', 'P95'],
      right: 12,
      textStyle: { color: '#6f7488', fontFamily: 'IBM Plex Mono, monospace' },
    },
    tooltip: {
      trigger: 'axis',
      valueFormatter: (value: number) => `${Number(value).toFixed(2)} ms`,
    },
    xAxis: {
      type: 'value',
      name: 'milliseconds',
      min: 0,
      axisLabel: { color: '#7b8090' },
      axisLine: { lineStyle: { color: '#c7cad3' } },
      splitLine: { lineStyle: { color: '#e2e3e8' } },
    },
    yAxis: {
      type: 'category',
      data: labels,
      axisLabel: {
        color: '#252a3d',
        fontFamily: 'IBM Plex Mono, monospace',
        fontSize: 10,
      },
      axisLine: { lineStyle: { color: '#c7cad3' } },
    },
    series: [
      {
        name: 'P50',
        type: 'bar',
        data: performance.measurements.map((value) => value.p50Milliseconds),
        itemStyle: { color: '#24a69a' },
        barMaxWidth: 16,
      },
      {
        name: 'P95',
        type: 'bar',
        data: performance.measurements.map((value) => value.p95Milliseconds),
        itemStyle: { color: '#6a63e8' },
        barMaxWidth: 16,
      },
    ],
  }
}

function formatMilliseconds(value: number) {
  if (value >= 1000) {
    return `${(value / 1000).toFixed(2)} s`
  }
  return `${value.toFixed(2)} ms`
}

function shortHash(value: string) {
  return `${value.slice(0, 10)}…${value.slice(-6)}`
}

function humanize(value: string) {
  return value.replaceAll('_', ' ')
}
