import { useQuery } from '@tanstack/react-query'

import {
  fetchEmbeddingSelectionFoundation,
  type EmbeddingSelectionFoundationDetail,
} from './researchApi'

type Candidate =
  EmbeddingSelectionFoundationDetail['candidates'][number]

const gateFailureLabels: Record<
  Candidate['gateFailureReasons'][number],
  string
> = {
  HELD_OUT_RECALL_AT_10_BELOW_MINIMUM: 'Recall@10 below gate',
  HELD_OUT_ZERO_HIT_CASES_ABOVE_MAXIMUM: 'zero-hit above gate',
  HELD_OUT_HARD_NEGATIVE_OUTRANK_RATE_ABOVE_MAXIMUM:
    'Hard Negative outrank above gate',
  HELD_OUT_CHINESE_RECALL_AT_10_BELOW_MINIMUM:
    'Chinese Recall@10 below gate',
  RUNTIME_IDENTITY_NOT_VERIFIED: 'runtime identity unverified',
  INPUT_TRUNCATION_DETECTED: 'input truncation detected',
}

function percentage(value: number, digits = 1) {
  return `${(value * 100).toFixed(digits)}%`
}

function candidateName(candidate: Candidate) {
  return candidate.candidateId === 'bge-m3'
    ? 'BGE-M3'
    : 'Qwen3 Embedding 0.6B'
}

function CandidateBallot({
  candidate,
  recallGate,
}: {
  candidate: Candidate
  recallGate: number
}) {
  const hardNegativeRate =
    candidate.heldOut.hardNegativeOutrankRate ?? 0

  return (
    <article
      className="model-ballot__candidate"
      data-gate={candidate.gateStatus}
      data-selected={candidate.selectedForIndexing}
      aria-label={`${candidateName(candidate)} ${candidate.gateStatus}`}
    >
      <div className="model-ballot__candidate-heading">
        <div>
          <span>{candidate.candidateId}</span>
          <strong>{candidateName(candidate)}</strong>
        </div>
        <em>{candidate.gateStatus}</em>
      </div>

      <code title={candidate.modelId}>{candidate.modelId}</code>

      <div className="model-ballot__recall">
        <span>Held-out Recall@10</span>
        <strong>{percentage(candidate.heldOut.recallAt10)}</strong>
        <div aria-hidden="true">
          <i
            style={{
              width: `${candidate.heldOut.recallAt10 * 100}%`,
            }}
          />
          <b style={{ left: `${recallGate * 100}%` }} />
        </div>
        <small>gate {percentage(recallGate, 0)}</small>
      </div>

      <dl className="model-ballot__metrics">
        <div>
          <dt>MRR</dt>
          <dd>{candidate.heldOut.mrr.toFixed(3)}</dd>
        </div>
        <div>
          <dt>NDCG@10</dt>
          <dd>{candidate.heldOut.ndcgAt10.toFixed(3)}</dd>
        </div>
        <div>
          <dt>Recall@5</dt>
          <dd>{percentage(candidate.heldOut.recallAt5, 0)}</dd>
        </div>
      </dl>

      <div className="model-ballot__diagnostics">
        <span>{candidate.heldOut.zeroHitCaseCount} zero-hit</span>
        <span>HN {percentage(hardNegativeRate)}</span>
        <span>
          zh {percentage(candidate.heldOutChineseRecallAt10, 0)}
        </span>
      </div>

      <div className="model-ballot__runtime">
        <span>
          {candidate.observation.contextsPerSecond.toFixed(3)} context/s
        </span>
        <span>
          max {candidate.observation.maximumDocumentTokens} / 1,024
        </span>
        <span>0 truncated</span>
      </div>

      <div className="model-ballot__revision">
        <span>revision</span>
        <code>{candidate.modelRevision.slice(0, 9)}</code>
        <span>Dev R@10</span>
        <strong>{percentage(candidate.development.recallAt10)}</strong>
      </div>

      {candidate.gateFailureReasons.length > 0 ? (
        <ul className="model-ballot__failures" aria-label="门禁失败原因">
          {candidate.gateFailureReasons.map((reason) => (
            <li key={reason}>{gateFailureLabels[reason]}</li>
          ))}
        </ul>
      ) : (
        <p className="model-ballot__pass">
          All pre-registered gates passed
        </p>
      )}

      {candidate.selectedForIndexing ? (
        <div className="model-ballot__selection">
          Selected for indexing foundation
        </div>
      ) : null}
    </article>
  )
}

export function EmbeddingSelectionCard({
  enabled,
}: {
  enabled: boolean
}) {
  const selectionQuery = useQuery({
    queryKey: ['embedding-selection-foundation'],
    queryFn: fetchEmbeddingSelectionFoundation,
    enabled,
  })
  const data = selectionQuery.data
  const isEmpty = data !== undefined && data.candidates.length === 0

  return (
    <section
      className="model-ballot"
      data-status={
        selectionQuery.isError
          ? 'UNAVAILABLE'
          : (data?.decision.status ?? 'PENDING')
      }
      aria-label="Embedding foundation selection"
    >
      <div className="model-ballot__heading">
        <div>
          <span>M8 / embedding foundation selection</span>
          <strong>
            {selectionQuery.isPending
              ? 'VERIFYING'
              : selectionQuery.isError
                ? 'UNAVAILABLE'
                : data?.decision.status}
          </strong>
        </div>
        {data ? (
          <code>{data.artifact.reportFingerprint.slice(0, 10)}</code>
        ) : null}
      </div>

      {selectionQuery.isPending ? (
        <div className="model-ballot__pending" aria-live="polite">
          <i />
          <i />
          <span>正在复核冻结配置、逐 Case 指标与门禁决策…</span>
        </div>
      ) : null}

      {selectionQuery.isError ? (
        <div className="model-ballot__error" role="alert">
          <strong>Selection report unavailable</strong>
          <p>
            Config、Report、Lexical Reference、Dataset 或 Corpus
            的身份无法交叉验证；不会展示候选胜负。
          </p>
        </div>
      ) : null}

      {isEmpty ? (
        <div className="model-ballot__error">
          <strong>No candidate result</strong>
          <p>报告通过了请求，但没有可展示的候选模型结果。</p>
        </div>
      ) : null}

      {data && !isEmpty ? (
        <>
          <div className="model-ballot__ledger">
            <span>{data.source.documentCount} filings</span>
            <span>
              {data.source.childCount.toLocaleString('en-US')} Children
            </span>
            <span>
              {data.source.developmentCaseCount} dev /{' '}
              {data.source.heldOutCaseCount} held-out
            </span>
            <strong>
              {data.runtimeProfile.quantization} ·{' '}
              {data.runtimeProfile.targetIsaProfile}
            </strong>
          </div>

          <div className="model-ballot__gate-note">
            <span>Pre-registered gate</span>
            <strong>
              R@10 ≥{' '}
              {percentage(
                data.selectionPolicy.minimumHeldOutRecallAt10,
                0,
              )}
            </strong>
            <code>
              zero-hit ≤{' '}
              {
                data.selectionPolicy
                  .maximumHeldOutZeroHitCaseCount
              }
            </code>
          </div>

          <div className="model-ballot__grid">
            {data.candidates.map((candidate) => (
              <CandidateBallot
                candidate={candidate}
                key={candidate.candidateId}
                recallGate={
                  data.selectionPolicy.minimumHeldOutRecallAt10
                }
              />
            ))}
          </div>

          <div className="model-ballot__reference">
            <span>Lexical reference · not in gate</span>
            <strong>
              R@10{' '}
              {percentage(
                data.lexicalReference.metrics.recallAt10,
              )}
            </strong>
            <code>
              MRR {data.lexicalReference.metrics.mrr.toFixed(3)}
            </code>
          </div>

          <div className="model-ballot__decision">
            <span>Decision</span>
            <strong>{data.decision.selectedCandidateId}</strong>
            <p>
              This immutable M8 record selects the candidate only. M9 index
              publication is verified independently in the dossier below.
            </p>
          </div>

          <div
            className="model-ballot__boundaries"
            aria-label="M8 能力边界"
          >
            <span>
              production approved:{' '}
              {String(data.capabilityBoundary.productionApproved)}
            </span>
            <span>
              final test{' '}
              {data.capabilityBoundary.finalTestAvailable
                ? 'available'
                : 'unavailable'}
            </span>
            <span>
              product retrieval{' '}
              {data.capabilityBoundary.productRetrievalAvailable
                ? 'available'
                : 'unavailable'}
            </span>
            <span>
              reranker{' '}
              {data.capabilityBoundary.rerankerEvaluated
                ? 'evaluated'
                : 'not evaluated'}
            </span>
          </div>

          <p className="model-ballot__disclosure">
            Runtime is one local CPU cache-build observation, not online
            latency or SLA · freeze{' '}
            {data.artifact.experimentCommit.slice(0, 9)} · held-out labels
            are not tuning inputs
          </p>
        </>
      ) : null}
    </section>
  )
}
