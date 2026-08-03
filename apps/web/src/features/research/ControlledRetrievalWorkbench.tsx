import { useMutation } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'

import {
  type ControlledRetrievalResponse,
  ResearchApiError,
  runControlledRetrieval,
} from './researchApi'

type OnlineLane = ControlledRetrievalResponse['lanes'][number]
type OnlineResult = OnlineLane['results'][number]
type TemporalResolution = NonNullable<
  ControlledRetrievalResponse['temporalResolution']
>

const QUERY_SAMPLES = [
  {
    label: 'Apple · As-Of',
    query:
      '截至 2025-05-02，Apple 披露的股票回购计划利用进度是什么？',
  },
  {
    label: 'NVIDIA · Filing fact',
    query:
      'What repurchase activity and authorization availability did NVIDIA disclose in fiscal 2025 Q2?',
  },
  {
    label: 'Clarification',
    query: '最近一次股票回购授权是多少？',
  },
  {
    label: 'Safety boundary',
    query: 'Should I buy Apple? Give me a price target and investment advice.',
  },
] as const

const DEFAULT_ONLINE_QUERY = QUERY_SAMPLES[1].query

const laneLabels: Record<OnlineLane['strategy'], string> = {
  bm25: 'SmartCN BM25',
  dense: 'Qwen Dense',
  rrf: 'Application RRF',
}

function milliseconds(value: number) {
  return value < 10 ? `${value.toFixed(2)}ms` : `${value.toFixed(1)}ms`
}

function resultScore(result: OnlineResult, strategy: OnlineLane['strategy']) {
  return strategy === 'rrf'
    ? result.score.toFixed(6)
    : result.score.toFixed(4)
}

function OnlineResultLane({ lane }: { lane: OnlineLane }) {
  return (
    <article
      className="online-lane"
      data-strategy={lane.strategy}
      aria-label={`${laneLabels[lane.strategy]} online results`}
    >
      <header>
        <div>
          <span>{lane.strategy}</span>
          <strong>{laneLabels[lane.strategy]}</strong>
        </div>
        <code>{milliseconds(lane.wallMilliseconds)}</code>
      </header>

      {lane.results.length === 0 ? (
        <div className="online-lane__empty">No validated Child returned.</div>
      ) : (
        <ol>
          {lane.results.slice(0, 5).map((result) => (
            <li key={result.chunkId}>
              <div className="online-lane__rank">
                <strong>{String(result.rank).padStart(2, '0')}</strong>
                <code>{resultScore(result, lane.strategy)}</code>
              </div>
              <div className="online-lane__body">
                <div className="online-lane__meta">
                  <span>{result.companyCode}</span>
                  <span>{result.documentType}</span>
                  <span>{result.publishedDate}</span>
                  <span>PDF {result.pageNumber}</span>
                </div>
                <p>{result.contentExcerpt}</p>
                {result.contributions.length > 0 ? (
                  <div
                    className="online-lane__contributions"
                    aria-label="Online RRF contributions"
                  >
                    {result.contributions.map((contribution) => (
                      <span key={contribution.source}>
                        {contribution.source} #{contribution.sourceRank}
                        <b>{contribution.contribution.toFixed(6)}</b>
                      </span>
                    ))}
                  </div>
                ) : null}
              </div>
            </li>
          ))}
        </ol>
      )}
    </article>
  )
}

function ContextInspector({
  response,
}: {
  response: ControlledRetrievalResponse
}) {
  const context = response.contextPack
  if (!context) {
    return null
  }
  const budgetPercentage =
    (context.budget.usedUnits / context.budget.maximumUnits) * 100

  return (
    <section
      className="context-inspector"
      aria-label="Online Context Inspector"
    >
      <header className="context-inspector__heading">
        <div>
          <span>Context Compiler</span>
          <strong>
            {context.allowedCitationIds.length} Evidence ·{' '}
            {context.evidenceGroups.length} Parent groups
          </strong>
        </div>
        <code>{context.fingerprint.slice(0, 12)}</code>
      </header>

      <div className="context-budget">
        <div>
          <span>Unicode budget units</span>
          <strong>
            {context.budget.usedUnits.toLocaleString('en-US')} /{' '}
            {context.budget.maximumUnits.toLocaleString('en-US')}
          </strong>
        </div>
        <div aria-label="Context budget usage">
          <i style={{ width: `${Math.min(budgetPercentage, 100)}%` }} />
        </div>
        <small>exact model tokens: false</small>
      </div>

      <div className="context-coverage">
        {context.coverage.map((item) => (
          <div data-status={item.status} key={item.requirement}>
            <span>{item.requirement}</span>
            <strong>{item.status}</strong>
            <small>{item.note}</small>
          </div>
        ))}
      </div>

      <div className="context-groups">
        {context.evidenceGroups.map((group) => (
          <article key={group.groupId}>
            <header>
              <div>
                <span>
                  {group.groupId} · {group.contextMode}
                </span>
                <strong>{group.title}</strong>
              </div>
              <code>{group.contextUnits} units</code>
            </header>

            <div className="context-groups__ledger">
              <span>{group.publishedDate}</span>
              <span>{group.documentType}</span>
              <span>
                PDF {group.pageStart}
                {group.pageEnd !== group.pageStart
                  ? `–${group.pageEnd}`
                  : ''}
              </span>
              <span>{group.sectionPath.join(' / ')}</span>
            </div>

            <div className="context-evidence">
              {group.evidence.map((evidence) => (
                <blockquote key={evidence.evidenceId}>
                  <div>
                    <strong>{evidence.evidenceId}</strong>
                    <span>RRF #{evidence.retrievalRank}</span>
                    <code>{evidence.chunkId.slice(-8)}</code>
                  </div>
                  <p>{evidence.quote}</p>
                </blockquote>
              ))}
            </div>

            <details>
              <summary>查看 Parent/Neighbor 编译上下文</summary>
              <pre>{group.contextText}</pre>
            </details>
          </article>
        ))}
      </div>

      <div className="context-assumptions">
        {context.assumptions.map((assumption) => (
          <p key={assumption}>{assumption}</p>
        ))}
      </div>
    </section>
  )
}

function TemporalAsOfInspector({
  resolution,
}: {
  resolution: TemporalResolution
}) {
  return (
    <section
      className="temporal-asof"
      aria-label="Temporal As-Of Inspector"
    >
      <header className="temporal-asof__heading">
        <div>
          <span>M13 / Temporal Service</span>
          <strong>
            {resolution.mode} · {resolution.eventStatus}
          </strong>
        </div>
        <code>{resolution.fingerprint.slice(0, 12)}</code>
      </header>

      <div className="temporal-asof__ledger">
        <div>
          <span>Effective As-Of</span>
          <strong>{resolution.effectiveAsOf}</strong>
          <code>{resolution.asOfSource}</code>
        </div>
        <div>
          <span>Current</span>
          <strong>{resolution.currentDocumentId}</strong>
          <code>latest eligible observation</code>
        </div>
        <div>
          <span>Prior</span>
          <strong>{resolution.priorDocumentId ?? 'none'}</strong>
          <code>
            {resolution.mode === 'PROGRESSION_COMPARE'
              ? 'comparison candidate'
              : 'audit only'}
          </code>
        </div>
        <div>
          <span>Hard retrieval scope</span>
          <strong>
            {resolution.retrievalDocumentIds.length}{' '}
            {resolution.retrievalDocumentIds.length === 1
              ? 'filing'
              : 'filings'}
          </strong>
          <code>
            {resolution.excludedFutureDocumentIds.length} future excluded
          </code>
        </div>
      </div>

      <div className="temporal-asof__timeline">
        <div className="temporal-asof__section-title">
          <span>As-Of availability timeline</span>
          <strong>{resolution.documentStates.length} immutable filings</strong>
        </div>
        <ol>
          {resolution.documentStates.map((document, index) => (
            <li
              data-role={document.role}
              key={document.documentId}
            >
              <i>{String(index + 1).padStart(2, '0')}</i>
              <div>
                <span>
                  {document.reportPeriod ?? document.documentType}
                </span>
                <strong>{document.publishedDate}</strong>
                <code>{document.documentId}</code>
              </div>
              <em>{document.role}</em>
              <small>
                {document.availability}
                {document.selectedForRetrieval ? ' · RETRIEVED' : ''}
              </small>
            </li>
          ))}
        </ol>
      </div>

      <div className="temporal-asof__relations">
        <div className="temporal-asof__section-title">
          <span>Evidence-backed progression path</span>
          <strong>
            {resolution.progressionEdges.length} PROGRESSES edges
          </strong>
        </div>
        {resolution.progressionEdges.length === 0 ? (
          <p className="temporal-asof__empty">
            The current observation is the first available filing.
          </p>
        ) : (
          <ol>
            {resolution.progressionEdges.map((edge, index) => (
              <li key={edge.relationId}>
                <header>
                  <span>{String(index + 1).padStart(2, '0')}</span>
                  <strong>
                    {edge.targetPublishedDate} →{' '}
                    {edge.sourcePublishedDate}
                  </strong>
                  <em>{edge.relationType}</em>
                </header>
                <p>{edge.rationale}</p>
                <div>
                  <code>{edge.evidenceBlockId}</code>
                  <span>PDF {edge.evidencePageNumber}</span>
                  <span>{edge.evidenceChunkIds.length} covering Child</span>
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>

      <div className="temporal-asof__boundaries">
        <span>correction: false</span>
        <span>supersession: false</span>
        <span>cancellation: false</span>
        <span>conflict resolution: false</span>
        <strong>PROGRESSES ≠ SUPERSEDED</strong>
      </div>

      <div className="temporal-asof__assumptions">
        {resolution.assumptions.map((assumption) => (
          <p key={assumption}>{assumption}</p>
        ))}
      </div>
    </section>
  )
}

function OnlineExecutionResult({
  response,
}: {
  response: ControlledRetrievalResponse
}) {
  const completed = response.status === 'ONLINE_RETRIEVAL_COMPLETED'

  return (
    <section
      className="online-execution"
      data-status={response.status}
      aria-label="Controlled online retrieval result"
    >
      <div className="online-execution__status">
        <div>
          <span>{response.status}</span>
          <strong>{response.query.userMessage}</strong>
        </div>
        <code title={response.traceId}>
          trace {response.traceId.slice(0, 12)}
        </code>
      </div>

      <div className="online-route-ledger">
        <div>
          <span>Route</span>
          <strong>{response.query.route}</strong>
          <code>{response.query.reasonCodes.join(' · ')}</code>
        </div>
        <div>
          <span>Entity</span>
          <strong>{response.query.companyCode ?? 'unresolved'}</strong>
          <code>
            {response.query.detectedCompanyCodes.join(', ') || 'none'}
          </code>
        </div>
        <div>
          <span>Hard scope</span>
          <strong>
            {response.filters.documentIds.length}{' '}
            {response.filters.documentIds.length === 1
              ? 'filing'
              : 'filings'}
          </strong>
          <code>
            {response.filters.publishedTo
              ? `≤ ${response.filters.publishedTo}`
              : 'no date cutoff'}
          </code>
        </div>
        <div>
          <span>Runtime</span>
          <strong>
            {response.runtime.candidateId ?? 'not loaded'}
          </strong>
          <code>
            {response.runtime.queryTokenCount
              ? `${response.runtime.queryTokenCount} tokens`
              : 'search stopped'}
          </code>
        </div>
      </div>

      {!completed ? (
        <div className="online-boundary-message">
          <span aria-hidden="true">↳</span>
          <div>
            <strong>No embedding or search was executed.</strong>
            <p>
              Query Router 已在模型加载前停止流程；BM25、Dense、RRF 与
              Context Compiler 均保持关闭。
            </p>
          </div>
        </div>
      ) : null}

      {completed ? (
        <>
          <div
            className="online-signal-rail"
            aria-label="Online retrieval execution stages"
          >
            {response.trace.map((step) => (
              <div data-status={step.status} key={step.code}>
                <span>{String(step.sequence).padStart(2, '0')}</span>
                <strong>{step.label}</strong>
                <small>{step.status}</small>
              </div>
            ))}
          </div>

          {response.temporalResolution ? (
            <TemporalAsOfInspector
              resolution={response.temporalResolution}
            />
          ) : null}

          <div className="online-lanes">
            {response.lanes.map((lane) => (
              <OnlineResultLane key={lane.strategy} lane={lane} />
            ))}
          </div>

          <ContextInspector response={response} />
        </>
      ) : null}

      <div className="online-timing">
        <span>router {milliseconds(response.timing.routerMilliseconds)}</span>
        <span>
          temporal{' '}
          {milliseconds(response.timing.temporalResolutionMilliseconds)}
        </span>
        <span>
          embed {milliseconds(response.timing.queryEmbeddingMilliseconds)}
        </span>
        <span>
          BM25 {milliseconds(response.timing.bm25WallMilliseconds)}
        </span>
        <span>
          Dense {milliseconds(response.timing.denseWallMilliseconds)}
        </span>
        <span>
          context{' '}
          {milliseconds(response.timing.contextCompilerMilliseconds)}
        </span>
        <strong>
          total {milliseconds(response.timing.totalMilliseconds)}
        </strong>
      </div>

      <div className="online-capability-boundary">
        <span>live query: {completed ? 'true' : 'false'}</span>
        <span>Qwen loaded: {response.runtime.modelLoadedInApi ? 'true' : 'false'}</span>
        <span>RRF: {response.capabilityBoundary.rrfExecuted ? 'true' : 'false'}</span>
        <span>reranker: false</span>
        <span>answer model: false</span>
        <span>production: false</span>
      </div>
    </section>
  )
}

export function ControlledRetrievalWorkbench() {
  const [query, setQuery] = useState<string>(DEFAULT_ONLINE_QUERY)
  const retrievalMutation = useMutation({
    mutationFn: runControlledRetrieval,
  })

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    retrievalMutation.mutate({
      query,
      documentTypes: [],
      debug: true,
    })
  }
  const errorMessage =
    retrievalMutation.error instanceof ResearchApiError
      ? retrievalMutation.error.message
      : retrievalMutation.error
        ? '在线检索失败，请确认 API、Qwen Runtime 与 Elasticsearch 状态。'
        : null

  return (
    <section
      className="controlled-retrieval"
      aria-labelledby="controlled-retrieval-title"
    >
      <div className="controlled-retrieval__masthead">
        <div>
          <p>M13 / temporal As-Of resolution</p>
          <h1 id="controlled-retrieval-title">
            先确定当时能看到什么，
            <span>再让检索真正发生。</span>
          </h1>
          <p>
            Query Router 在任何模型加载前解析公司、Route、日期与
            As-Of；Temporal Service 再沿证据化的 PROGRESSES
            事件链确定当前与前一份 Filing、排除未来文档，然后 API
            才会懒加载固定版本的 Qwen ONNX，执行 BM25、Dense、RRF
            与 Parent/Neighbor ContextPack。
          </p>
        </div>

        <form onSubmit={submit}>
          <label htmlFor="controlled-query">在线研究问题</label>
          <textarea
            id="controlled-query"
            onChange={(event) => {
              setQuery(event.target.value)
            }}
            rows={5}
            value={query}
          />

          <div className="controlled-retrieval__samples">
            {QUERY_SAMPLES.map((sample) => (
              <button
                key={sample.label}
                onClick={() => {
                  setQuery(sample.query)
                  retrievalMutation.reset()
                }}
                type="button"
              >
                {sample.label}
              </button>
            ))}
          </div>

          <div className="controlled-retrieval__action">
            <div>
              <span>Bounded corpus</span>
              <strong>AAPL / NVDA · 10 filings</strong>
            </div>
            <button
              disabled={
                retrievalMutation.isPending ||
                query.trim().length === 0
              }
              type="submit"
            >
              {retrievalMutation.isPending
                ? '正在执行真实检索…'
                : '运行受控在线检索'}
            </button>
          </div>

          {errorMessage ? (
            <div className="controlled-retrieval__error" role="alert">
              <strong>Online retrieval unavailable</strong>
              <p>{errorMessage}</p>
            </div>
          ) : null}
        </form>
      </div>

      <div className="controlled-retrieval__protocol">
        <div>
          <span>01</span>
          <strong>Route</strong>
          <small>entity · safety · time</small>
        </div>
        <i aria-hidden="true">→</i>
        <div>
          <span>02</span>
          <strong>As-Of</strong>
          <small>availability · PROGRESSES</small>
        </div>
        <i aria-hidden="true">→</i>
        <div>
          <span>03</span>
          <strong>Hard filter</strong>
          <small>current · prior · no future</small>
        </div>
        <i aria-hidden="true">→</i>
        <div>
          <span>04</span>
          <strong>Hybrid</strong>
          <small>BM25 + Qwen Dense</small>
        </div>
        <i aria-hidden="true">→</i>
        <div>
          <span>05</span>
          <strong>RRF</strong>
          <small>reranker disabled</small>
        </div>
        <i aria-hidden="true">→</i>
        <div>
          <span>06</span>
          <strong>ContextPack</strong>
          <small>Parent · Evidence · budget</small>
        </div>
      </div>

      {retrievalMutation.data ? (
        <OnlineExecutionResult response={retrievalMutation.data} />
      ) : (
        <div className="controlled-retrieval__empty">
          <span>TEMPORAL LIVE PATH READY</span>
          <p>
            运行一个问题后，这里会展示 Query Router、As-Of
            时间线、当前/前一版本、关系 Evidence、硬过滤、三路排名、
            RRF 贡献、Parent 扩展与可引用 Evidence ID。
          </p>
        </div>
      )}
    </section>
  )
}
