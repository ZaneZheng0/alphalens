import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import {
  fetchRerankerDebugCase,
  fetchRerankerSelectionFoundation,
  type RerankerDebugCaseDetail,
  type RerankerSelectionFoundationDetail,
} from './researchApi'

type Candidate =
  RerankerSelectionFoundationDetail['candidates'][number]
type DebugLane = RerankerDebugCaseDetail['lanes'][number]
type DebugResult = DebugLane['results'][number]

const DEFAULT_DEBUG_CASE = 'nvda_2025_q2_repurchase_state'

const candidateLabels: Record<Candidate['candidateId'], string> = {
  'bge-reranker-v2-m3': 'BGE Reranker v2 M3',
  'qwen3-reranker-0.6b': 'Qwen3 Reranker 0.6B',
}

const laneLabels: Record<DebugLane['strategy'], string> = {
  rrf: 'Frozen RRF',
  'bge-reranker-v2-m3': 'BGE Reranker',
  'qwen3-reranker-0.6b': 'Qwen3 Reranker',
}

const failureLabels: Record<string, string> = {
  HELD_OUT_NDCG_AT_10_BELOW_RRF_BASELINE:
    'Held-out NDCG@10 below frozen RRF baseline',
  HELD_OUT_RECALL_AT_10_BELOW_RRF_BASELINE:
    'Held-out Recall@10 below frozen RRF baseline',
  HELD_OUT_ZERO_HIT_CASES_ABOVE_RRF_BASELINE:
    'Held-out zero-hit count above RRF baseline',
  HELD_OUT_HARD_NEGATIVE_OUTRANK_RATE_ABOVE_RRF_BASELINE:
    'Hard Negative outrank rate above RRF baseline',
  HELD_OUT_CHINESE_RECALL_AT_10_BELOW_BASELINE:
    'Chinese Recall@10 below frozen baseline',
  RUNTIME_IDENTITY_NOT_VERIFIED: 'Runtime identity not verified',
  INPUT_TRUNCATION_DETECTED: 'Input truncation detected',
}

function percentage(value: number, digits = 1) {
  return `${(value * 100).toFixed(digits)}%`
}

function signedDelta(value: number) {
  return `${value >= 0 ? '+' : ''}${value.toFixed(6)}`
}

function gatePosition(value: number) {
  const percentagePosition = ((value + 0.22) / 0.22) * 100
  return `${Math.max(2, Math.min(98, percentagePosition))}%`
}

function movement(result: DebugResult) {
  if (result.rankMovement > 0) {
    return `↑ ${result.rankMovement}`
  }
  if (result.rankMovement < 0) {
    return `↓ ${Math.abs(result.rankMovement)}`
  }
  return '—'
}

function BaselineBoard({
  data,
}: {
  data: RerankerSelectionFoundationDetail
}) {
  const metrics = data.baselineRrf

  return (
    <article
      className="reranker-audit__candidate reranker-audit__candidate--baseline"
      aria-label="Frozen RRF retained baseline"
    >
      <div className="reranker-audit__candidate-heading">
        <div>
          <span>fallback / baseline</span>
          <strong>Application RRF</strong>
        </div>
        <em>RETAINED</em>
      </div>

      <div className="reranker-audit__primary-metric">
        <span>Held-out NDCG@10</span>
        <strong>{metrics.ndcgAt10.toFixed(6)}</strong>
        <small>strict non-regression floor</small>
      </div>

      <dl>
        <div>
          <dt>Recall@10</dt>
          <dd>{percentage(metrics.recallAt10)}</dd>
        </div>
        <div>
          <dt>MRR</dt>
          <dd>{metrics.mrr.toFixed(6)}</dd>
        </div>
        <div>
          <dt>Zero-hit</dt>
          <dd>{metrics.zeroHitCaseCount}</dd>
        </div>
      </dl>

      <div className="reranker-audit__baseline-rule">
        <i />
        <span>0.000000 delta required</span>
      </div>

      <p>
        No candidate may replace this lane when held-out NDCG@10 regresses,
        even by a very small measured amount.
      </p>
    </article>
  )
}

function CandidateBoard({ candidate }: { candidate: Candidate }) {
  const delta = candidate.ndcgAt10DeltaFromRrf

  return (
    <article
      className="reranker-audit__candidate"
      data-candidate={candidate.candidateId}
      data-gate={candidate.gatePassed ? 'PASSED' : 'FAILED'}
      aria-label={`${candidateLabels[candidate.candidateId]} ${
        candidate.gatePassed ? 'PASSED' : 'FAILED'
      }`}
    >
      <div className="reranker-audit__candidate-heading">
        <div>
          <span>{candidate.candidateId}</span>
          <strong>{candidateLabels[candidate.candidateId]}</strong>
        </div>
        <em>{candidate.gatePassed ? 'PASSED' : 'FAILED'}</em>
      </div>

      <div className="reranker-audit__primary-metric">
        <span>Held-out NDCG@10</span>
        <strong>{candidate.heldOut.ndcgAt10.toFixed(6)}</strong>
        <small>
          delta <b>{signedDelta(delta)}</b>
        </small>
      </div>

      <div className="reranker-audit__gate-rail" aria-label="NDCG gate delta">
        <i />
        <span style={{ left: gatePosition(delta) }} />
        <small>−0.22</small>
        <b>RRF 0</b>
      </div>

      <dl>
        <div>
          <dt>Recall@10</dt>
          <dd>{percentage(candidate.heldOut.recallAt10)}</dd>
        </div>
        <div>
          <dt>MRR</dt>
          <dd>{candidate.heldOut.mrr.toFixed(6)}</dd>
        </div>
        <div>
          <dt>HN outrank</dt>
          <dd>
            {percentage(
              candidate.heldOut.hardNegativeOutrankRate ?? 0,
            )}
          </dd>
        </div>
      </dl>

      <div className="reranker-audit__runtime">
        <span>{candidate.observation.pairCount} pairs</span>
        <span>
          {candidate.observation.pairsPerSecond.toFixed(3)} pairs/s
        </span>
        <span>
          {candidate.observation.scoringSeconds.toFixed(1)}s total
        </span>
        <span>
          max {candidate.observation.maximumPairTokens} / 1,024
        </span>
        <span>{candidate.observation.truncatedInputCount} truncated</span>
      </div>

      <ul>
        {candidate.gateFailureReasons.map((reason) => (
          <li key={reason}>
            <i>×</i>
            {failureLabels[reason] ?? reason}
          </li>
        ))}
      </ul>
    </article>
  )
}

function DebugLaneBoard({ lane }: { lane: DebugLane }) {
  return (
    <article
      className="reranker-replay__lane"
      data-strategy={lane.strategy}
      aria-label={`${laneLabels[lane.strategy]} reranked results`}
    >
      <div className="reranker-replay__lane-heading">
        <div>
          <span>{lane.strategy}</span>
          <strong>{laneLabels[lane.strategy]}</strong>
        </div>
        <div>
          <code>NDCG {lane.metrics.ndcgAt10.toFixed(3)}</code>
          <em>
            {lane.gatePassed === null
              ? 'BASELINE'
              : lane.gatePassed
                ? 'PASSED'
                : 'FAILED'}
          </em>
        </div>
      </div>

      {lane.results.length === 0 ? (
        <div className="reranker-replay__empty">
          No frozen candidate returned.
        </div>
      ) : (
        <ol>
          {lane.results.slice(0, 5).map((result) => (
            <li key={result.chunkId}>
              <div className="reranker-replay__movement">
                <strong>{String(result.rank).padStart(2, '0')}</strong>
                <em data-direction={Math.sign(result.rankMovement)}>
                  {movement(result)}
                </em>
                <small>RRF #{result.rrfRank}</small>
              </div>
              <div className="reranker-replay__result">
                <div>
                  <span>{result.companyCode}</span>
                  <span>PDF {result.pageNumber}</span>
                  <code>{result.score.toFixed(6)}</code>
                </div>
                <p>{result.contentExcerpt}</p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </article>
  )
}

export function RerankerSelectionCard({
  enabled,
}: {
  enabled: boolean
}) {
  const [selectedCaseId, setSelectedCaseId] = useState(
    DEFAULT_DEBUG_CASE,
  )
  const foundationQuery = useQuery({
    queryKey: ['reranker-selection-foundation'],
    queryFn: fetchRerankerSelectionFoundation,
    enabled,
  })
  const data = foundationQuery.data
  const activeCaseId =
    data?.cases.some((item) => item.caseId === selectedCaseId) === true
      ? selectedCaseId
      : data?.cases.at(0)?.caseId
  const debugQuery = useQuery({
    queryKey: ['reranker-debug-case', activeCaseId],
    queryFn: () => fetchRerankerDebugCase(activeCaseId ?? ''),
    enabled: enabled && activeCaseId !== undefined,
  })
  const debug = debugQuery.data
  const bge = data?.candidates.find(
    (candidate) => candidate.candidateId === 'bge-reranker-v2-m3',
  )
  const selectedCandidate = data?.candidates.find(
    (candidate) => candidate.selected,
  )

  return (
    <section
      className="reranker-audit"
      data-status={
        foundationQuery.isError
          ? 'UNAVAILABLE'
          : (data?.decision.status ?? 'VERIFYING')
      }
      aria-label="Reranker selection audit"
    >
      <div className="reranker-audit__heading">
        <div>
          <span>M11 / cross-encoder reranker audit</span>
          <strong>
            {foundationQuery.isPending
              ? 'VERIFYING'
              : foundationQuery.isError
                ? 'UNAVAILABLE'
                : data?.decision.status.replaceAll('_', ' ')}
          </strong>
        </div>
        {data ? (
          <code>{data.artifact.reportFingerprint.slice(0, 10)}</code>
        ) : null}
      </div>

      {foundationQuery.isPending ? (
        <div className="reranker-audit__pending" aria-live="polite">
          <i />
          <span>正在复核 960 个 Pair、严格门禁与 M10 RRF 来源…</span>
        </div>
      ) : null}

      {foundationQuery.isError ? (
        <div className="reranker-audit__error" role="alert">
          <strong>Reranker selection report unavailable</strong>
          <p>
            M11 Config、Report、逐 Case 指标、M10 RRF
            来源或实时索引无法交叉验证；不会展示模型淘汰结论。
          </p>
        </div>
      ) : null}

      {data && data.cases.length === 0 ? (
        <div className="reranker-audit__error">
          <strong>No frozen Reranker Debug Case</strong>
          <p>M11 报告没有可重放的 Case，不展示候选选择结论。</p>
        </div>
      ) : null}

      {data && data.cases.length > 0 ? (
        <>
          <div className="reranker-audit__verdict">
            <div>
              <span>Pre-registered decision</span>
              <strong>
                {selectedCandidate
                  ? `${candidateLabels[selectedCandidate.candidateId]} passed the foundation gate.`
                  : 'No reranker passed. Keep RRF.'}
              </strong>
            </div>
            <p>
              {selectedCandidate ? (
                <>
                  The selected foundation candidate still does not enable a
                  live API, answer path, or production approval.
                </>
              ) : (
                <>
                  BGE missed the strict NDCG non-regression gate by{' '}
                  <b>
                    {bge
                      ? signedDelta(bge.ndcgAt10DeltaFromRrf)
                      : 'unknown'}
                  </b>
                  ; Qwen regressed materially. The gate was not changed after
                  observing held-out scores.
                </>
              )}
            </p>
          </div>

          <div className="reranker-audit__ledger">
            <div>
              <span>Frozen pool</span>
              <strong>
                {data.source.caseCount} Cases ×{' '}
                {data.source.candidatePoolSize} RRF candidates
              </strong>
              <code>{data.source.aliasName}</code>
            </div>
            <div>
              <span>Runtime</span>
              <strong>
                {data.runtimeProfile.quantization} ·{' '}
                {data.runtimeProfile.executionProvider}
              </strong>
              <code>
                batch {data.runtimeProfile.batchSize} · max{' '}
                {data.runtimeProfile.maximumInputTokens}
              </code>
            </div>
            <div>
              <span>Fallback strategy</span>
              <strong>{data.decision.fallbackStrategy}</strong>
              <code>{data.artifact.runId.slice(0, 12)}</code>
            </div>
          </div>

          <div className="reranker-audit__candidate-grid">
            <BaselineBoard data={data} />
            {data.candidates.map((candidate) => (
              <CandidateBoard
                key={candidate.candidateId}
                candidate={candidate}
              />
            ))}
          </div>

          <div className="reranker-replay">
            <div className="reranker-replay__heading">
              <div>
                <span>Frozen rank movement replay</span>
                <strong>Compare RRF → BGE → Qwen without loading models</strong>
              </div>
              <label>
                Debug Case
                <select
                  aria-label="Reranker Debug Case"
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
              <div className="reranker-replay__pending" aria-live="polite">
                正在读取三路冻结排名与位次变化…
              </div>
            ) : null}

            {debugQuery.isError ? (
              <div className="reranker-replay__error" role="alert">
                <strong>Reranker Debug Case unavailable</strong>
                <p>该 Case 的 RRF/BGE/Qwen 排名无法从冻结报告重放。</p>
              </div>
            ) : null}

            {debug ? (
              <>
                <div className="reranker-replay__query">
                  <span>{debug.split}</span>
                  <strong>{debug.query.rawQuery}</strong>
                  <code>{debug.query.companyCodes.join(', ')}</code>
                </div>

                <div className="reranker-replay__lanes">
                  {debug.lanes.map((lane) => (
                    <DebugLaneBoard key={lane.strategy} lane={lane} />
                  ))}
                </div>
              </>
            ) : null}
          </div>

          <div className="reranker-audit__boundary">
            <span>reranker evaluated: true</span>
            <span>
              reranker selected:{' '}
              {String(data.capabilityBoundary.rerankerSelected)}
            </span>
            <span>fallback strategy: rrf</span>
            <span>frozen replay: true</span>
            <span>live query API: false</span>
            <span>model loaded in API: false</span>
            <span>product retrieval: false</span>
            <span>production approved: false</span>
          </div>

          <p className="reranker-audit__disclosure">
            This is one frozen two-company foundation evaluation, not an
            unbiased final test. Rejecting a nearly tied BGE result is a
            governance decision under the committed gate, not evidence that
            RRF is universally better than Cross-Encoders.
          </p>
        </>
      ) : null}
    </section>
  )
}
