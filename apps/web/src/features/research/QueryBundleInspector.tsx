import type {
  AgentQueryBundle,
  AgentResearchFilters,
} from './agentApi'

interface QueryBundleInspectorProps {
  bundle: AgentQueryBundle | null
  query: string
  submittedFilters: AgentResearchFilters
}

const FIELD_LABELS: Record<string, string> = {
  company_code: 'Company',
  date_range: 'Date range',
  as_of: 'As-Of',
  event_types: 'Event type',
  document_types: 'Document type',
  benchmark: 'Benchmark',
  window_sessions: 'Event window',
}

export function QueryBundleInspector({
  bundle,
  query,
  submittedFilters,
}: QueryBundleInspectorProps) {
  return (
    <section
      className="query-bundle-inspector"
      aria-label="Submitted request and normalized QueryBundle"
    >
      <header>
        <div>
          <span>M18 / query contract</span>
          <strong>提交值与归一化边界分开记录</strong>
        </div>
        <code>
          {bundle ? bundle.fingerprint.slice(0, 12) : 'not-normalized'}
        </code>
      </header>

      <div className="query-bundle-inspector__compare">
        <article>
          <header>
            <span>Submitted request</span>
            <strong>浏览器发送的原始控制值</strong>
          </header>
          <p>{query}</p>
          <dl>
            <Field label="Company" value={list(submittedFilters.companyCodes)} />
            <Field
              label="Date range"
              value={`${value(submittedFilters.dateFrom)} → ${value(
                submittedFilters.dateTo,
              )}`}
            />
            <Field label="As-Of" value={value(submittedFilters.asOf)} />
            <Field label="Event" value={list(submittedFilters.eventTypes)} />
            <Field
              label="Document"
              value={list(submittedFilters.documentTypes)}
            />
            <Field
              label="Benchmark"
              value={value(submittedFilters.benchmark)}
            />
            <Field
              label="Window"
              value={
                submittedFilters.windowSessions
                  ? `${submittedFilters.windowSessions} sessions`
                  : 'auto'
              }
            />
          </dl>
        </article>

        <article data-normalized={Boolean(bundle)}>
          <header>
            <span>Normalized QueryBundle</span>
            <strong>服务端最终执行边界</strong>
          </header>
          {bundle ? (
            <>
              <div className="query-bundle-inspector__route">
                <span>{bundle.route}</span>
                <strong>{bundle.companyCode ?? 'UNRESOLVED'}</strong>
                <em>{bundle.windowSessions ?? '—'} sessions</em>
              </div>
              <dl>
                <Field label="Date range" value={`${value(bundle.dateFrom)} → ${value(bundle.dateTo)}`} />
                <Field label="As-Of" value={value(bundle.asOf)} />
                <Field label="Event" value={list(bundle.eventTypes)} />
                <Field label="Document" value={list(bundle.documentTypes)} />
                <Field label="Benchmark" value={value(bundle.benchmark)} />
                <Field
                  label="Metadata scope"
                  value={bundle.metadataFilter.applicableDocumentScope}
                />
              </dl>
            </>
          ) : (
            <p className="query-bundle-inspector__empty">
              Planner 尚未形成 QueryBundle；停止态会保留原因与 Trace ID。
            </p>
          )}
        </article>
      </div>

      {bundle ? (
        <div className="query-bundle-inspector__audit">
          <div>
            <span>Field source ledger</span>
            <ul>
              {Object.entries(bundle.fieldSources).map(([field, source]) => (
                <li data-source={source} key={field}>
                  <strong>{FIELD_LABELS[field] ?? field}</strong>
                  <span>{source}</span>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <span>Final metadata filter</span>
            <code>{JSON.stringify(bundle.metadataFilter)}</code>
          </div>
          <div>
            <span>Warnings</span>
            {bundle.warnings.length > 0 ? (
              <ul>
                {bundle.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            ) : (
              <p>No normalization warnings.</p>
            )}
          </div>
          <div>
            <span>Config identity</span>
            <code>
              {bundle.configVersion} · {bundle.configFingerprint.slice(0, 12)}
            </code>
          </div>
        </div>
      ) : null}
    </section>
  )
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}

function list(values: string[]) {
  return values.length > 0 ? values.join(' · ') : 'auto'
}

function value(candidate: string | null | undefined) {
  return candidate || 'auto'
}
