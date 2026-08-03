import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import {
  fetchHybridRetrievalFoundation,
  fetchRetrievalDebugCase,
  type HybridRetrievalFoundationDetail,
  type RetrievalDebugCaseDetail,
} from './researchApi'

type Strategy =
  HybridRetrievalFoundationDetail['strategies'][number]
type DebugLane = RetrievalDebugCaseDetail['lanes'][number]

const DEFAULT_DEBUG_CASE = 'nvda_2025_q2_repurchase_state'

const strategyLabels: Record<Strategy['strategy'], string> = {
  bm25: 'SmartCN BM25',
  dense: 'Qwen Dense',
  rrf: 'Application RRF',
}
function percentage(value: number, digits = 1) {
  return `${(value * 100).toFixed(digits)}%`
}

function score(value: number, strategy: DebugLane['strategy']) {
  return strategy === 'rrf' ? value.toFixed(6) : value.toFixed(4)
}

function StrategyBoard({ strategy }: { strategy: Strategy }) {
  return (
    <article
      className="retrieval-observatory__strategy"
      data-strategy={strategy.strategy}
      aria-label={`${strategyLabels[strategy.strategy]} held-out metrics`}
    >
      <div className="retrieval-observatory__strategy-heading">
        <span>{strategy.strategy}</span>
        <strong>{strategyLabels[strategy.strategy]}</strong>
      </div>

      <div className="retrieval-observatory__recall">
        <span>Held-out Recall@10</span>
        <strong>{percentage(strategy.heldOut.recallAt10)}</strong>
        <div aria-hidden="true">
          <i
            style={{
              width: `${strategy.heldOut.recallAt10 * 100}%`,
            }}
          />
        </div>
      </div>

      <dl>
        <div>
          <dt>MRR</dt>
          <dd>{strategy.heldOut.mrr.toFixed(3)}</dd>
        </div>
        <div>
          <dt>NDCG@10</dt>
          <dd>{strategy.heldOut.ndcgAt10.toFixed(3)}</dd>
        </div>
        <div>
          <dt>Zero-hit</dt>
          <dd>{strategy.heldOut.zeroHitCaseCount}</dd>
        </div>
      </dl>

      <div className="retrieval-observatory__strategy-foot">
        <span>
          HN{' '}
          {percentage(
            strategy.heldOut.hardNegativeOutrankRate ?? 0,
          )}
        </span>
        <span>
          zh {percentage(strategy.heldOutChineseRecallAt10, 0)}
        </span>
        <span>
          Dev R@10 {percentage(strategy.development.recallAt10, 0)}
        </span>
      </div>
    </article>
  )
}

function ResultLane({ lane }: { lane: DebugLane }) {
  return (
    <article
      className="retrieval-lane"
      data-strategy={lane.strategy}
      aria-label={`${strategyLabels[lane.strategy]} ranked results`}
    >
      <div className="retrieval-lane__heading">
        <div>
          <span>{lane.strategy}</span>
          <strong>{strategyLabels[lane.strategy]}</strong>
        </div>
        <code>R@10 {percentage(lane.metrics.recallAt10, 0)}</code>
      </div>

      {lane.results.length === 0 ? (
        <div className="retrieval-lane__empty">No ranked Child returned.</div>
      ) : (
        <ol>
          {lane.results.slice(0, 5).map((result) => (
            <li key={result.chunkId}>
              <div className="retrieval-lane__rank">
                <strong>{String(result.rank).padStart(2, '0')}</strong>
                <code>{score(result.score, lane.strategy)}</code>
              </div>
              <div className="retrieval-lane__result">
                <div>
                  <span>{result.companyCode}</span>
                  <span>PDF {result.pageNumber}</span>
                  <code title={result.chunkId}>
                    {result.chunkId.slice(-8)}
                  </code>
                </div>
                <p>{result.contentExcerpt}</p>
                {result.contributions.length > 0 ? (
                  <div
                    className="retrieval-lane__contributions"
                    aria-label="RRF contributions"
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

export function HybridRetrievalCard({
  enabled,
}: {
  enabled: boolean
}) {
  const [selectedCaseId, setSelectedCaseId] = useState(
    DEFAULT_DEBUG_CASE,
  )
  const foundationQuery = useQuery({
    queryKey: ['hybrid-retrieval-foundation'],
    queryFn: fetchHybridRetrievalFoundation,
    enabled,
  })
  const data = foundationQuery.data
  const activeCaseId =
    data?.cases.some((item) => item.caseId === selectedCaseId) === true
      ? selectedCaseId
      : data?.cases.at(0)?.caseId
  const debugQuery = useQuery({
    queryKey: ['retrieval-debug-case', activeCaseId],
    queryFn: () => fetchRetrievalDebugCase(activeCaseId ?? ''),
    enabled: enabled && activeCaseId !== undefined,
  })
  const debug = debugQuery.data

  return (
    <section
      className="retrieval-observatory"
      data-status={
        foundationQuery.isError
          ? 'UNAVAILABLE'
          : (data?.decision.status ?? 'VERIFYING')
      }
      aria-label="Hybrid retrieval observatory"
    >
      <div className="retrieval-observatory__heading">
        <div>
          <span>M10 / real-index hybrid retrieval</span>
          <strong>
            {foundationQuery.isPending
              ? 'VERIFYING'
              : foundationQuery.isError
                ? 'UNAVAILABLE'
                : data?.gate.passed
                  ? 'RRF GATE PASSED'
                  : 'RRF GATE FAILED'}
          </strong>
        </div>
        {data ? (
          <code>{data.artifact.reportFingerprint.slice(0, 10)}</code>
        ) : null}
      </div>

      {foundationQuery.isPending ? (
        <div
          className="retrieval-observatory__pending"
          aria-live="polite"
        >
          <i />
          <span>正在复核三路排名、稳定标签、RRF 贡献与 M9 Alias…</span>
        </div>
      ) : null}

      {foundationQuery.isError ? (
        <div className="retrieval-observatory__error" role="alert">
          <strong>Hybrid retrieval report unavailable</strong>
          <p>
            Config、Report、逐 Case 指标或 Elasticsearch Alias
            无法交叉验证；不会展示 RRF 通过结论。
          </p>
        </div>
      ) : null}

      {data && data.cases.length === 0 ? (
        <div className="retrieval-observatory__error">
          <strong>No frozen Debug Case</strong>
          <p>评测报告没有可重放的 QueryBundle。</p>
        </div>
      ) : null}

      {data && data.cases.length > 0 ? (
        <>
          <div className="retrieval-observatory__ledger">
            <div>
              <span>Frozen run</span>
              <strong>
                {data.source.caseCount} Cases ·{' '}
                {data.source.indexedChildCount.toLocaleString('en-US')}{' '}
                Children
              </strong>
              <code>{data.artifact.runId.slice(0, 12)}</code>
            </div>
            <div>
              <span>Search target</span>
              <strong>{data.source.aliasName}</strong>
              <code>{data.source.indexName}</code>
            </div>
            <div>
              <span>Decision</span>
              <strong>{data.decision.recommendedStrategy ?? 'none'}</strong>
              <code>{data.decision.status}</code>
            </div>
          </div>

          <div className="retrieval-observatory__strategy-grid">
            {data.strategies.map((strategy) => (
              <StrategyBoard
                key={strategy.strategy}
                strategy={strategy}
              />
            ))}
          </div>

          <div
            className="retrieval-observatory__protocol"
            aria-label="M10 retrieval protocol"
          >
            <div>
              <span>BM25</span>
              <strong>Top {data.parameters.bm25TopK}</strong>
              <small>{data.parameters.bm25Fields.join(' + ')}</small>
            </div>
            <i aria-hidden="true">+</i>
            <div>
              <span>Dense</span>
              <strong>Top {data.parameters.denseTopK}</strong>
              <small>
                HNSW candidates {data.parameters.denseNumCandidates}
              </small>
            </div>
            <i aria-hidden="true">→</i>
            <div data-selected>
              <span>RRF</span>
              <strong>k={data.parameters.rrfRankConstant}</strong>
              <small>application-layer · equal weights</small>
            </div>
          </div>

          <div className="retrieval-debug">
            <div className="retrieval-debug__heading">
              <div>
                <span>Frozen retrieval replay</span>
                <strong>Inspect one QueryBundle across all lanes</strong>
              </div>
              <label>
                Debug Case
                <select
                  aria-label="Retrieval Debug Case"
                  onChange={(event) => {
                    setSelectedCaseId(event.target.value)
                  }}
                  value={activeCaseId}
                >
                  {data.cases.map((item) => (
                    <option key={item.caseId} value={item.caseId}>
                      {item.companyCode} · {item.caseId}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {debugQuery.isPending ? (
              <div
                className="retrieval-debug__pending"
                aria-live="polite"
              >
                正在读取冻结排名与贡献…
              </div>
            ) : null}

            {debugQuery.isError ? (
              <div className="retrieval-debug__error" role="alert">
                <strong>Debug Case unavailable</strong>
                <p>该 Case 的三路结果无法从冻结报告重放。</p>
              </div>
            ) : null}

            {debug ? (
              <>
                <div className="retrieval-debug__query">
                  <div>
                    <span>Raw query</span>
                    <strong>{debug.query.rawQuery}</strong>
                  </div>
                  <dl>
                    <div>
                      <dt>Filter</dt>
                      <dd>{debug.query.companyCodes.join(', ')}</dd>
                    </div>
                    <div>
                      <dt>Tokens</dt>
                      <dd>{debug.queryTokenCount}</dd>
                    </div>
                    <div>
                      <dt>Route</dt>
                      <dd>{debug.query.route}</dd>
                    </div>
                  </dl>
                </div>

                <div className="retrieval-debug__lanes">
                  {debug.lanes.map((lane) => (
                    <ResultLane key={lane.strategy} lane={lane} />
                  ))}
                </div>

                <div className="retrieval-debug__timing">
                  <span>
                    query embed{' '}
                    {debug.timing.queryEmbeddingMilliseconds.toFixed(1)}ms
                  </span>
                  <span>
                    BM25 {debug.timing.bm25WallMilliseconds.toFixed(1)}ms
                  </span>
                  <span>
                    Dense {debug.timing.denseWallMilliseconds.toFixed(1)}ms
                  </span>
                  <span>
                    fusion {debug.timing.fusionMilliseconds.toFixed(1)}ms
                  </span>
                </div>
              </>
            ) : null}
          </div>

          <div className="retrieval-observatory__boundary">
            <span>real index Eval: true</span>
            <span>frozen replay: true</span>
            <span>live query API: false</span>
            <span>answer path: false</span>
            <span>reranker: not evaluated</span>
            <span>production approved: false</span>
          </div>

          <p className="retrieval-observatory__disclosure">
            RRF improves held-out ranking quality in this frozen two-company
            foundation observation. The panel replays the measured run; it
            does not execute an arbitrary online query or generate an answer.
          </p>
        </>
      ) : null}
    </section>
  )
}
