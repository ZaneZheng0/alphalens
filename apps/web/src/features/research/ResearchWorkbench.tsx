import { useMutation, useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'

import {
  fetchCitationDetail,
  fetchDocumentChunks,
  fetchDocumentIndex,
  fetchDocumentParse,
  fetchRetrievalEvalFoundation,
  fetchTemporalCorpusFoundation,
  ResearchApiError,
  runFixtureResearch,
  SUPPORTED_RESEARCH_QUERY,
  type ResearchTaskSnapshot,
} from './researchApi'
import { useResearchWorkspaceStore } from './researchStore'
import { useLocale } from '../../app/localeContext'
import { AgentExecutionWorkbench } from './AgentExecutionWorkbench'
import { ControlledRetrievalWorkbench } from './ControlledRetrievalWorkbench'
import { EmbeddingSelectionCard } from './EmbeddingSelectionCard'
import { FoundationIndexCard } from './FoundationIndexCard'
import { HybridRetrievalCard } from './HybridRetrievalCard'
import { RerankerSelectionCard } from './RerankerSelectionCard'

function TraceLedger({ snapshot }: { snapshot: ResearchTaskSnapshot }) {
  return (
    <aside className="trace-ledger" aria-label="执行轨迹">
      <div className="panel-heading">
        <span>Trace ledger</span>
        <strong>{snapshot.trace.length} steps</strong>
      </div>

      <ol className="trace-list">
        {snapshot.trace.map((step) => (
          <li key={step.code}>
            <span className="trace-sequence">
              {String(step.sequence).padStart(2, '0')}
            </span>
            <div>
              <strong>{step.label}</strong>
              <p>{step.detail}</p>
              <code>{step.code}</code>
            </div>
          </li>
        ))}
      </ol>

      <dl className="trace-meta">
        <div>
          <dt>Task</dt>
          <dd>{snapshot.taskId}</dd>
        </div>
        <div>
          <dt>Trace</dt>
          <dd>{snapshot.traceId}</dd>
        </div>
        <div>
          <dt>Schema</dt>
          <dd>{snapshot.schemaVersion}</dd>
        </div>
      </dl>
    </aside>
  )
}

function AnswerPanel({ snapshot }: { snapshot: ResearchTaskSnapshot }) {
  const selectedCitationId = useResearchWorkspaceStore(
    (state) => state.selectedCitationId,
  )
  const selectCitation = useResearchWorkspaceStore(
    (state) => state.selectCitation,
  )

  return (
    <section className="answer-panel" aria-labelledby="answer-heading">
      <div className="panel-heading">
        <span>Structured answer</span>
        <strong data-status={snapshot.answer.status}>
          {snapshot.answer.status}
        </strong>
      </div>

      <div className="answer-copy">
        <p className="answer-kicker">事件摘要</p>
        <h2 id="answer-heading">{snapshot.answer.summary}</h2>
      </div>

      <div className="claim-stack" aria-label="核心结论">
        {snapshot.answer.claims.map((claim) => {
          const claimCitations = snapshot.citations.filter(
            (citation) => citation.claimId === claim.claimId,
          )

          return (
            <article className="claim-card" key={claim.claimId}>
              <div className="claim-header">
                <span>Core claim</span>
                <strong>{claim.supportStatus}</strong>
              </div>
              <p>{claim.text}</p>
              <div className="citation-row" aria-label="Claim 引用">
                {claimCitations.map((citation) => (
                  <button
                    className="citation-chip"
                    data-selected={
                      selectedCitationId === citation.citationId
                        ? 'true'
                        : 'false'
                    }
                    key={citation.citationId}
                    onClick={() => {
                      selectCitation(citation.citationId)
                    }}
                    type="button"
                  >
                    <span>{citation.evidenceId}</span>
                    PDF {citation.pageNumber}
                  </button>
                ))}
              </div>
            </article>
          )
        })}
      </div>

      <div className="answer-notes">
        <section>
          <h3>口径说明</h3>
          {snapshot.answer.assumptions.map((assumption) => (
            <p key={assumption}>{assumption}</p>
          ))}
        </section>
        <section>
          <h3>当前限制</h3>
          {snapshot.answer.limitations.map((limitation) => (
            <p key={limitation}>{limitation}</p>
          ))}
        </section>
      </div>
    </section>
  )
}

function EvidencePanel() {
  const [selectedTemporalCompany, setSelectedTemporalCompany] =
    useState('AAPL')
  const selectedCitationId = useResearchWorkspaceStore(
    (state) => state.selectedCitationId,
  )
  const citationQuery = useQuery({
    queryKey: ['citation', selectedCitationId],
    queryFn: () => {
      if (!selectedCitationId) {
        throw new ResearchApiError('尚未选择引用。')
      }
      return fetchCitationDetail(selectedCitationId)
    },
    enabled: selectedCitationId !== null,
  })
  const parsedDocumentId = citationQuery.data?.document.documentId ?? null
  const parseQuery = useQuery({
    queryKey: ['document-parse', parsedDocumentId],
    queryFn: () => {
      if (!parsedDocumentId) {
        throw new ResearchApiError('尚未解析文档身份。')
      }
      return fetchDocumentParse(parsedDocumentId)
    },
    enabled: parsedDocumentId !== null,
  })
  const chunkQuery = useQuery({
    queryKey: ['document-chunks', parsedDocumentId],
    queryFn: () => {
      if (!parsedDocumentId) {
        throw new ResearchApiError('尚未解析文档身份。')
      }
      return fetchDocumentChunks(parsedDocumentId)
    },
    enabled: parsedDocumentId !== null,
  })
  const indexQuery = useQuery({
    queryKey: ['document-index', parsedDocumentId],
    queryFn: () => {
      if (!parsedDocumentId) {
        throw new ResearchApiError('尚未解析文档身份。')
      }
      return fetchDocumentIndex(parsedDocumentId)
    },
    enabled: parsedDocumentId !== null,
  })
  const retrievalEvalQuery = useQuery({
    queryKey: ['retrieval-eval-foundation'],
    queryFn: fetchRetrievalEvalFoundation,
    enabled: parsedDocumentId !== null,
  })
  const temporalCorpusQuery = useQuery({
    queryKey: ['temporal-corpus-foundation'],
    queryFn: fetchTemporalCorpusFoundation,
    enabled: parsedDocumentId !== null,
  })
  const selectedTimeline =
    temporalCorpusQuery.data?.timelines.find(
      (timeline) => timeline.companyCode === selectedTemporalCompany,
    ) ?? temporalCorpusQuery.data?.timelines.at(0)

  return (
    <aside className="evidence-panel" aria-labelledby="evidence-heading">
      <div className="panel-heading">
        <span id="evidence-heading">Evidence folio</span>
        <strong>Server resolved</strong>
      </div>

      {!selectedCitationId ? (
        <div className="evidence-empty">
          <span aria-hidden="true">↗</span>
          <p>选择 Claim 旁的引用，查看服务端解析的原文位置。</p>
        </div>
      ) : null}

      {citationQuery.isPending && selectedCitationId ? (
        <div className="evidence-loading" aria-live="polite">
          正在解析引用元数据…
        </div>
      ) : null}

      {citationQuery.isError ? (
        <div className="evidence-error" role="alert">
          引用解析失败，请重新选择。
        </div>
      ) : null}

      {citationQuery.data ? (
        <div className="evidence-folio">
          <div className="document-stamp">
            <span>{citationQuery.data.document.companyCode}</span>
            <strong>{citationQuery.data.document.documentType}</strong>
          </div>

          <p className="folio-label">Public filing</p>
          <h2>{citationQuery.data.document.title}</h2>

          <dl className="document-meta">
            <div>
              <dt>发布</dt>
              <dd>{citationQuery.data.document.publishedDate}</dd>
            </div>
            <div>
              <dt>PDF 页</dt>
              <dd>{citationQuery.data.citation.pageNumber}</dd>
            </div>
            <div>
              <dt>印刷页码</dt>
              <dd>{citationQuery.data.citation.pageLabel}</dd>
            </div>
          </dl>

          <blockquote>{citationQuery.data.citation.quote}</blockquote>

          <div className="evidence-provenance">
            <span>{citationQuery.data.citation.evidenceId}</span>
            <code>{citationQuery.data.citation.blockId}</code>
          </div>

          <div
            className="snapshot-record"
            data-available={
              citationQuery.data.document.contentAvailable ? 'true' : 'false'
            }
          >
            <div>
              <span>Immutable source</span>
              <strong>
                {citationQuery.data.document.contentAvailable
                  ? 'VALIDATED'
                  : 'NOT INGESTED'}
              </strong>
            </div>
            <code title={citationQuery.data.document.sourceHash}>
              {citationQuery.data.document.sourceHash.slice(0, 18)}…
              {citationQuery.data.document.sourceHash.slice(-8)}
            </code>
          </div>

          <div
            className="parse-record"
            data-status={
              parseQuery.isError
                ? 'UNAVAILABLE'
                : (parseQuery.data?.status ?? 'PENDING')
            }
          >
            <div className="parse-record__heading">
              <div>
                <span>DocumentIR</span>
                <strong>
                  {parseQuery.isPending
                    ? 'VERIFYING'
                    : parseQuery.isError
                      ? 'UNAVAILABLE'
                      : parseQuery.data?.status}
                </strong>
              </div>
              {parseQuery.data ? (
                <code>
                  {parseQuery.data.parser.name}{' '}
                  {parseQuery.data.parser.version}
                </code>
              ) : null}
            </div>

            {parseQuery.isError ? (
              <p className="parse-record__message">
                解析制品状态无法验证；来源快照仍可独立检查。
              </p>
            ) : null}

            {parseQuery.data?.status === 'NOT_STARTED' ? (
              <p className="parse-record__message">
                来源已固定，但尚未生成与当前 Parser 版本匹配的 DocumentIR。
              </p>
            ) : null}

            {parseQuery.data?.artifactAvailable ? (
              <>
                <dl className="parse-metrics">
                  <div>
                    <dt>Pages</dt>
                    <dd>
                      {parseQuery.data.pageCount?.toLocaleString('en-US')}
                    </dd>
                  </div>
                  <div>
                    <dt>Text blocks</dt>
                    <dd>
                      {parseQuery.data.textBlockCount?.toLocaleString(
                        'en-US',
                      )}
                    </dd>
                  </div>
                  <div>
                    <dt>Structural</dt>
                    <dd>
                      {parseQuery.data.parseQuality === null
                        ? '—'
                        : `${(parseQuery.data.parseQuality * 100).toFixed(1)}%`}
                    </dd>
                  </div>
                </dl>
                <div className="parse-contract">
                  <span>{parseQuery.data.coordinateSystem}</span>
                  <span>
                    config {parseQuery.data.parser.configVersion}
                  </span>
                </div>
                <p className="parse-record__disclosure">
                  结构质量只衡量提取完整性；未评估语义准确率。
                </p>
              </>
            ) : null}
          </div>

          <div
            className="chunk-record"
            data-status={
              chunkQuery.isError
                ? 'UNAVAILABLE'
                : (chunkQuery.data?.status ?? 'PENDING')
            }
          >
            <div className="chunk-record__heading">
              <div>
                <span>Context units</span>
                <strong>
                  {chunkQuery.isPending
                    ? 'VERIFYING'
                    : chunkQuery.isError
                      ? 'UNAVAILABLE'
                      : chunkQuery.data?.status}
                </strong>
              </div>
              {chunkQuery.data ? (
                <code>{chunkQuery.data.chunking.configVersion}</code>
              ) : null}
            </div>

            {chunkQuery.isError ? (
              <p className="chunk-record__message">
                ChunkSet 状态无法验证；DocumentIR 与来源快照仍可独立检查。
              </p>
            ) : null}

            {chunkQuery.data?.status === 'NOT_STARTED' ? (
              <p className="chunk-record__message">
                {chunkQuery.data.parseAvailable
                  ? 'DocumentIR 已就绪，但尚未生成与当前 ChunkConfig 匹配的 ChunkSet。'
                  : '需要先生成当前 Parser 版本对应的 DocumentIR。'}
              </p>
            ) : null}

            {chunkQuery.data?.artifactAvailable ? (
              <>
                <dl className="chunk-metrics">
                  <div>
                    <dt>Parents</dt>
                    <dd>
                      {chunkQuery.data.parentCount?.toLocaleString('en-US')}
                    </dd>
                  </div>
                  <div>
                    <dt>Children</dt>
                    <dd>
                      {chunkQuery.data.childCount?.toLocaleString('en-US')}
                    </dd>
                  </div>
                  <div>
                    <dt>Child max</dt>
                    <dd>
                      {chunkQuery.data.maximumChildUnits?.toLocaleString(
                        'en-US',
                      )}
                    </dd>
                  </div>
                </dl>
                <div className="chunk-contract">
                  <span>Parent → Child</span>
                  <span>
                    {chunkQuery.data.chunking.tokenizerName}{' '}
                    {chunkQuery.data.chunking.tokenizerVersion}
                  </span>
                  <span>
                    prefix {chunkQuery.data.chunking.contextPrefixVersion}
                  </span>
                </div>
                <p className="chunk-record__disclosure">
                  Budget units, not model tokens · deterministic prefix · no
                  retrieval
                </p>
              </>
            ) : null}
          </div>

          <div
            className="index-record"
            data-status={
              indexQuery.isError
                ? 'UNAVAILABLE'
                : (indexQuery.data?.status ?? 'PENDING')
            }
          >
            <div className="index-record__heading">
              <div>
                <span>Index foundation</span>
                <strong>
                  {indexQuery.isPending
                    ? 'VERIFYING'
                    : indexQuery.isError
                      ? 'UNAVAILABLE'
                      : indexQuery.data?.status}
                </strong>
              </div>
              {indexQuery.data ? (
                <code>{indexQuery.data.indexing.configVersion}</code>
              ) : null}
            </div>

            {indexQuery.isError ? (
              <p className="index-record__message">
                Embedding 或索引身份无法验证；上游来源与 ChunkSet
                仍可独立检查。
              </p>
            ) : null}

            {indexQuery.data?.status === 'NOT_STARTED' ? (
              <p className="index-record__message">
                {indexQuery.data.chunkAvailable
                  ? 'Child 已就绪；尚未生成当前 Fixture EmbeddingConfig 对应的 EmbeddingSet。'
                  : '需要先生成当前 ChunkConfig 对应的 Child Context Units。'}
              </p>
            ) : null}

            {indexQuery.data?.status === 'EMBEDDED' ? (
              <p className="index-record__message">
                {indexQuery.data.engineAvailable
                  ? indexQuery.data.pluginVerified === false
                    ? 'EmbeddingSet 已固定，但 Elasticsearch 缺少匹配的版本或 SmartCN 插件。'
                    : 'EmbeddingSet 已固定；当前物理索引尚未通过完整发布检查。'
                  : 'EmbeddingSet 已固定；Elasticsearch 当前不可用或尚未启动。'}
              </p>
            ) : null}

            {indexQuery.data?.status === 'INDEXED_UNPUBLISHED' ? (
              <p className="index-record__message">
                物理索引已通过结构检查，但稳定 Alias 尚未指向该版本。
              </p>
            ) : null}

            {indexQuery.data?.embeddingAvailable ? (
              <>
                <div className="index-gate">
                  <div>
                    <span>Production candidate gate</span>
                    <small>
                      {
                        indexQuery.data.candidateGate
                          .goldDatasetStatus
                      }
                    </small>
                  </div>
                  <strong>{indexQuery.data.candidateGate.selectionStatus}</strong>
                </div>

                <dl className="index-metrics">
                  <div>
                    <dt>Dimensions</dt>
                    <dd>
                      {indexQuery.data.embedding.dimensions.toLocaleString(
                        'en-US',
                      )}
                    </dd>
                  </div>
                  <div>
                    <dt>Indexed</dt>
                    <dd>
                      {indexQuery.data.indexedDocumentCount?.toLocaleString(
                        'en-US',
                      ) ?? '—'}
                    </dd>
                  </div>
                  <div>
                    <dt>Analyzer</dt>
                    <dd>{indexQuery.data.indexing.textAnalyzer}</dd>
                  </div>
                </dl>

                <div
                  className="index-pipeline"
                  aria-label="索引发布链"
                >
                  <span data-verified={indexQuery.data.chunkAvailable}>
                    Child {indexQuery.data.expectedChildCount ?? '—'}
                  </span>
                  <i aria-hidden="true">→</i>
                  <span data-verified={indexQuery.data.embeddingAvailable}>
                    Fixture vector
                  </span>
                  <i aria-hidden="true">→</i>
                  <span data-verified={indexQuery.data.indexAvailable}>
                    HNSW
                  </span>
                  <i aria-hidden="true">→</i>
                  <span
                    data-verified={
                      indexQuery.data.aliasTargetVerified === true
                    }
                  >
                    Current alias
                  </span>
                </div>

                <div className="index-contract">
                  <span>{indexQuery.data.embedding.provider}</span>
                  <span>
                    {indexQuery.data.indexing.engine}{' '}
                    {indexQuery.data.engineVersion ?? '8.x'}
                  </span>
                  <span>
                    {indexQuery.data.indexing.denseVectorSimilarity} · HNSW
                  </span>
                </div>
                <p className="index-record__disclosure">
                  This card audits the historical M5 single-document Fixture
                  index · M9 separately publishes the selected Qwen corpus
                  index · neither index powers this fixed answer
                </p>
              </>
            ) : null}
          </div>

          <div
            className="eval-record"
            data-status={
              retrievalEvalQuery.isError
                ? 'UNAVAILABLE'
                : (retrievalEvalQuery.data?.status ?? 'PENDING')
            }
          >
            <div className="eval-record__heading">
              <div>
                <span>M6 Eval snapshot</span>
                <strong>
                  {retrievalEvalQuery.isPending
                    ? 'VERIFYING'
                    : retrievalEvalQuery.isError
                      ? 'UNAVAILABLE'
                      : retrievalEvalQuery.data?.status}
                </strong>
              </div>
              {retrievalEvalQuery.data ? (
                <code>
                  {retrievalEvalQuery.data.dataset.datasetVersion.replace(
                    'finance-hard-negative-',
                    '',
                  )}
                </code>
              ) : null}
            </div>

            {retrievalEvalQuery.isError ? (
              <p className="eval-record__message">
                Gold Dataset、Baseline Report 或候选模型门禁的身份无法验证。
              </p>
            ) : null}

            {retrievalEvalQuery.data ? (
              <>
                <div className="eval-ledger">
                  <span>
                    {retrievalEvalQuery.data.dataset.caseCount} cases
                  </span>
                  <span>
                    {retrievalEvalQuery.data.dataset.hardNegativeCount} hard
                    negatives
                  </span>
                  <strong>
                    {
                      retrievalEvalQuery.data.candidateGate
                        .selectionStatus
                    }
                  </strong>
                </div>

                <dl className="eval-metrics">
                  <div>
                    <dt>Recall@5</dt>
                    <dd>
                      {(
                        retrievalEvalQuery.data.baseline.metrics.recallAt5 *
                        100
                      ).toFixed(0)}
                      %
                    </dd>
                  </div>
                  <div>
                    <dt>Recall@10</dt>
                    <dd>
                      {(
                        retrievalEvalQuery.data.baseline.metrics
                          .recallAt10 * 100
                      ).toFixed(0)}
                      %
                    </dd>
                  </div>
                  <div>
                    <dt>MRR</dt>
                    <dd>
                      {retrievalEvalQuery.data.baseline.metrics.mrr.toFixed(
                        3,
                      )}
                    </dd>
                  </div>
                </dl>

                <div
                  className="eval-calibration"
                  aria-label="词法基线语言切片"
                >
                  {retrievalEvalQuery.data.languageSlices.map(
                    (languageSlice) => {
                      const percentage =
                        languageSlice.metrics.recallAt10 * 100
                      return (
                        <div
                          className="eval-calibration__row"
                          key={languageSlice.language}
                        >
                          <span>{languageSlice.language}</span>
                          <div aria-hidden="true">
                            <i
                              style={{
                                width: `${Math.max(percentage, 2)}%`,
                              }}
                            />
                          </div>
                          <strong>{percentage.toFixed(0)}%</strong>
                        </div>
                      )
                    },
                  )}
                </div>

                <div className="eval-contract">
                  <span>stable Block spans</span>
                  <span>development only</span>
                  <span>
                    NDCG@10{' '}
                    {retrievalEvalQuery.data.baseline.metrics.ndcgAt10.toFixed(
                      3,
                    )}
                  </span>
                </div>
                <p className="eval-record__disclosure">
                  Lexical BM25 pipeline smoke · English source · Chinese
                  failures retained · historical pre-selection boundary
                </p>
              </>
            ) : null}
          </div>

          <div
            className="temporal-record"
            data-status={
              temporalCorpusQuery.isError
                ? 'UNAVAILABLE'
                : (temporalCorpusQuery.data?.status ?? 'PENDING')
            }
          >
            <div className="temporal-record__heading">
              <div>
                <span>M7 temporal snapshot</span>
                <strong>
                  {temporalCorpusQuery.isPending
                    ? 'VERIFYING'
                    : temporalCorpusQuery.isError
                      ? 'UNAVAILABLE'
                      : temporalCorpusQuery.data?.status}
                </strong>
              </div>
              {temporalCorpusQuery.data ? (
                <code>
                  {temporalCorpusQuery.data.corpus.corpusVersion.replace(
                    'temporal_repurchase_',
                    '',
                  )}
                </code>
              ) : null}
            </div>

            {temporalCorpusQuery.isError ? (
              <p className="temporal-record__message">
                Corpus、Batch Report 或 held-out Dataset
                的身份无法验证；不会展示未校验的时间线。
              </p>
            ) : null}

            {temporalCorpusQuery.data ? (
              <>
                <div className="temporal-ledger">
                  <span>
                    {temporalCorpusQuery.data.corpus.documentCount} filings
                  </span>
                  <span>
                    {temporalCorpusQuery.data.corpus.companyCount} companies
                  </span>
                  <span>
                    {temporalCorpusQuery.data.corpus.relationCount} edges
                  </span>
                  <strong>
                    {
                      temporalCorpusQuery.data.capabilityBoundary
                        .modelSelectionStatus
                    }
                  </strong>
                </div>

                <dl className="temporal-split">
                  <div>
                    <dt>Development</dt>
                    <dd>
                      {
                        temporalCorpusQuery.data.dataset
                          .developmentCaseCount
                      }{' '}
                      cases
                    </dd>
                  </div>
                  <div>
                    <dt>Held-out</dt>
                    <dd>
                      {temporalCorpusQuery.data.dataset.heldOutCaseCount}{' '}
                      cases
                    </dd>
                  </div>
                  <div>
                    <dt>Evidence</dt>
                    <dd>
                      {temporalCorpusQuery.data.dataset.evidenceCount}
                    </dd>
                  </div>
                </dl>

                <div
                  className="temporal-company-switch"
                  aria-label="公司时间线"
                >
                  {temporalCorpusQuery.data.timelines.map((timeline) => (
                    <button
                      aria-label={`${timeline.companyCode} ${timeline.split}`}
                      aria-pressed={
                        selectedTimeline?.companyCode ===
                        timeline.companyCode
                      }
                      key={timeline.companyCode}
                      onClick={() => {
                        setSelectedTemporalCompany(timeline.companyCode)
                      }}
                      type="button"
                    >
                      <span>{timeline.companyCode}</span>
                      <small>{timeline.split}</small>
                    </button>
                  ))}
                </div>

                {selectedTimeline ? (
                  <section
                    className="temporal-chain"
                    aria-label={`${selectedTimeline.companyCode} 回购事件时间线`}
                  >
                    <div className="temporal-chain__title">
                      <div>
                        <span>{selectedTimeline.companyName}</span>
                        <strong>
                          {selectedTimeline.events[0]?.status}
                        </strong>
                      </div>
                      <code>
                        {selectedTimeline.relations.length} PROGRESSES
                      </code>
                    </div>

                    <ol>
                      {selectedTimeline.documents.map(
                        (document, index) => (
                          <li key={document.documentId}>
                            <i aria-hidden="true">
                              {String(index + 1).padStart(2, '0')}
                            </i>
                            <div>
                              <span>
                                {document.reportPeriod ??
                                  document.documentType}
                              </span>
                              <strong>{document.publishedDate}</strong>
                              <small>
                                {document.pageCount} pages ·{' '}
                                {document.childCount} Children
                              </small>
                            </div>
                            <em
                              data-evidence={
                                document.relationEvidenceBlockIds.length >
                                0
                              }
                            >
                              {document.relationEvidenceBlockIds.length >
                              0
                                ? 'EVIDENCE'
                                : 'BASE'}
                            </em>
                          </li>
                        ),
                      )}
                    </ol>
                  </section>
                ) : null}

                <div className="temporal-contract">
                  <span>company isolated</span>
                  <span>event-chain isolated</span>
                  <span>
                    {
                      temporalCorpusQuery.data.pipeline
                        .chunkConfigVersion
                    }
                  </span>
                </div>
                <p className="temporal-record__disclosure">
                  Frozen before M8 · Temporal RAG unavailable ·
                  adversarial split deferred · held-out labels are not
                  tuning inputs
                </p>
              </>
            ) : null}
          </div>

          <div className="source-actions">
            {citationQuery.data.document.contentAvailable ? (
              <a
                className="source-link"
                href={citationQuery.data.document.contentUrl}
                rel="noreferrer"
                target="_blank"
              >
                打开 AlphaLens 快照
                <span aria-hidden="true">↗</span>
              </a>
            ) : (
              <div className="snapshot-pending">
                快照尚未摄入，当前只能访问官方来源。
              </div>
            )}

            <a
              className="source-link source-link--secondary"
              href={citationQuery.data.document.sourceUrl}
              rel="noreferrer"
              target="_blank"
            >
              打开官方原文
              <span aria-hidden="true">↗</span>
            </a>
          </div>

          <p className="folio-disclaimer">
            M9 已将 M8 选出的 Qwen Vector Artifact 发布为 10 份 filing、
            2,610 个 Child 的独立 Elasticsearch Foundation Index；当前固定
            回答仍不调用该索引。M10 已评测 Hybrid Retrieval，M11
            已严格拒绝两款未通过门禁的 Reranker；产品检索、PDF.js
            页面渲染和交互高亮仍未启用。
          </p>
        </div>
      ) : null}
    </aside>
  )
}

function EmptyWorkbench() {
  return (
    <section className="workbench-empty" aria-label="尚未运行研究问题">
      <span className="empty-index">M11</span>
      <div>
        <h2>模型不仅要能赢，还必须按冻结规则赢。</h2>
        <p>
          运行上方固定问题后，页面会展示确定性 Trace、结构化 Claim、
          服务端 Citation、来源快照、DocumentIR 与 Parent-Child
          ChunkSet、Fixture Index、稳定 Evidence/Hard Negative、Lexical
          Reference、Apple / NVIDIA 公司隔离的 filing 时间线、
          BGE-M3 / Qwen3-Embedding 的 pinned ONNX held-out 对比、Qwen
          语料索引与 Alias 发布记录，以及真实 BM25 / Dense / RRF
          冻结检索结果和两款 Cross-Encoder Reranker
          的严格非回退门禁。不会执行产品答案检索或答案模型调用。
        </p>
      </div>
    </section>
  )
}

export function ResearchWorkbench() {
  const { text } = useLocale()
  const [activeMode, setActiveMode] = useState<
    'agent' | 'retrieval' | 'audit'
  >('agent')
  const [query, setQuery] = useState(SUPPORTED_RESEARCH_QUERY)
  const selectCitation = useResearchWorkspaceStore(
    (state) => state.selectCitation,
  )
  const resetSelection = useResearchWorkspaceStore(
    (state) => state.resetSelection,
  )
  const researchMutation = useMutation({
    mutationFn: runFixtureResearch,
    onMutate: () => {
      resetSelection()
    },
    onSuccess: (snapshot) => {
      const firstCitation = snapshot.citations.at(0)
      if (firstCitation) {
        selectCitation(firstCitation.citationId)
      }
    },
  })

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    researchMutation.mutate(query)
  }

  const requestError = researchMutation.error
  const requestErrorMessage =
    requestError instanceof ResearchApiError
      ? requestError.message
      : requestError
        ? '研究请求失败，请确认 API 已启动后重试。'
        : null
  const supportedQuery =
    requestError instanceof ResearchApiError
      ? requestError.supportedQuery
      : undefined

  const focusPrimaryResearch = () => {
    setActiveMode('agent')
    window.setTimeout(() => {
      document.getElementById('agent-query')?.focus()
    }, 0)
  }

  return (
    <section className="research-command-center">
      <header className="research-home-hero">
        <div className="research-home-hero__copy">
          <span className="research-home-hero__eyebrow">
            {text('可核验事件研究', 'Evidence-backed event research')}
          </span>
          <h1>
            {text(
              '输入一个问题，得到可核验的结论。',
              'Ask one question. Get a verifiable conclusion.',
            )}
          </h1>
          <p>
            {text(
              '确定公司与截止日期后，AlphaLens 会把当时可见的 Filing、行情计算和原文引用组织进同一条可恢复任务。',
              'Set the company and As-Of date. AlphaLens keeps visible filings, market calculations, and source citations in one recoverable task.',
            )}
          </p>
          <div className="research-home-hero__actions">
            <button onClick={focusPrimaryResearch} type="button">
              {text('直接开始提问', 'Start with a question')}
            </button>
            <span>
              {text(
                '默认进入引导式研究，可随时切换到检索或审计视图。',
                'Guided research is the default; retrieval and audit remain one click away.',
              )}
            </span>
          </div>
        </div>
        <dl
          aria-label={text('当前演示数据范围', 'Current demo coverage')}
          className="research-home-stats"
        >
          <div><dt>{text('不可变文档', 'Documents')}</dt><dd>123</dd></div>
          <div><dt>{text('事件链', 'Event chains')}</dt><dd>31</dd></div>
          <div><dt>{text('评测样本', 'Eval cases')}</dt><dd>200</dd></div>
          <div><dt>{text('真实坏例', 'Retained failures')}</dt><dd>10</dd></div>
        </dl>
      </header>

      <nav className="research-mode-tabs" aria-label={text('研究模式', 'Research modes')} role="tablist">
        <button
          aria-controls="research-mode-panel"
          aria-selected={activeMode === 'agent'}
          id="research-tab-agent"
          onClick={() => setActiveMode('agent')}
          role="tab"
          tabIndex={activeMode === 'agent' ? 0 : -1}
          type="button"
        >
          <strong>{text('引导式研究', 'Guided research')}</strong>
          <small>{text('从问题到验证后答案', 'Question to validated answer')}</small>
        </button>
        <button
          aria-controls="research-mode-panel"
          aria-selected={activeMode === 'retrieval'}
          id="research-tab-retrieval"
          onClick={() => setActiveMode('retrieval')}
          role="tab"
          tabIndex={activeMode === 'retrieval' ? 0 : -1}
          type="button"
        >
          <strong>{text('检索实验室', 'Retrieval lab')}</strong>
          <small>{text('查看 BM25、Dense 与 RRF', 'Inspect BM25, Dense, and RRF')}</small>
        </button>
        <button
          aria-controls="research-mode-panel"
          aria-selected={activeMode === 'audit'}
          id="research-tab-audit"
          onClick={() => setActiveMode('audit')}
          role="tab"
          tabIndex={activeMode === 'audit' ? 0 : -1}
          type="button"
        >
          <strong>{text('证据审计', 'Evidence audit')}</strong>
          <small>{text('回放冻结模型与索引门禁', 'Replay frozen model and index gates')}</small>
        </button>
      </nav>

      <div
        aria-labelledby={`research-tab-${activeMode}`}
        className="research-mode-panel"
        id="research-mode-panel"
        role="tabpanel"
      >
        {activeMode === 'agent' ? <AgentExecutionWorkbench /> : null}
        {activeMode === 'retrieval' ? <ControlledRetrievalWorkbench /> : null}
        {activeMode === 'audit' ? (
          <div className="research-audit-mode">
            <section className="query-console" aria-labelledby="research-title">
              <div className="query-intro">
                <p className="eyebrow">M11 / cross-encoder reranker audit</p>
                <h1 id="research-title">
                  {text('一条结论，', 'One conclusion,')}
                  <span>{text('一条可检查的证据链。', 'one inspectable evidence chain.')}</span>
                </h1>
                <p>
                  {text(
                    '这里回放冻结的 Parser、Parent-Child、Embedding、Hybrid Retrieval 与 Reranker 门禁，用于解释为什么最终保留 Qwen Dense + BM25 + RRF，而没有强行上线未通过评测的 Reranker。',
                    'Replay the frozen parser, Parent-Child, embedding, hybrid retrieval, and reranker gates to see why the final path keeps Qwen Dense + BM25 + RRF and rejects rerankers that did not pass evaluation.',
                  )}
                </p>
              </div>

              <form className="query-form" onSubmit={handleSubmit}>
                <label htmlFor="research-query">{text('研究问题', 'Research question')}</label>
                <textarea
                  id="research-query"
                  name="research-query"
                  onChange={(event) => {
                    setQuery(event.target.value)
                  }}
                  rows={4}
                  value={query}
                />

                <div className="query-actions">
                  <div className="fixture-tags" aria-label="执行边界">
                    <span>10 immutable filings</span>
                    <span>2 companies</span>
                    <span>company held-out</span>
                    <span>Qwen ONNX CPU</span>
                    <span>BM25 + Dense + RRF</span>
                    <span>No reranker passed</span>
                    <span>No product retrieval</span>
                    <span>No answer model</span>
                  </div>
                  <button
                    className="run-button"
                    disabled={researchMutation.isPending || query.trim().length === 0}
                    type="submit"
                  >
                    {researchMutation.isPending
                      ? text('正在组装证据…', 'Assembling evidence…')
                      : text('运行冻结审计', 'Run frozen audit')}
                  </button>
                </div>

                {requestErrorMessage ? (
                  <div className="query-error" role="alert">
                    <div>
                      <strong>{text('研究切片未完成', 'Audit did not complete')}</strong>
                      <p>{requestErrorMessage}</p>
                    </div>
                    {supportedQuery ? (
                      <button
                        onClick={() => {
                          setQuery(supportedQuery)
                        }}
                        type="button"
                      >
                        {text('恢复支持的问题', 'Restore supported question')}
                      </button>
                    ) : null}
                  </div>
                ) : null}
              </form>
            </section>

            {researchMutation.data ? (
              <section className="research-result" aria-label="研究结果">
                <div className="result-strip">
                  <span className="result-status"><i aria-hidden="true" />Task completed</span>
                  <span>Retrieval: {researchMutation.data.execution.retrievalPerformed ? 'performed' : 'not performed'}</span>
                  <span>Model: {researchMutation.data.execution.modelCalled ? 'called' : 'not called'}</span>
                  <code>{researchMutation.data.route}</code>
                </div>

                <EmbeddingSelectionCard enabled />
                <FoundationIndexCard enabled />
                <HybridRetrievalCard enabled />
                <RerankerSelectionCard enabled />

                <div className="workbench-grid">
                  <TraceLedger snapshot={researchMutation.data} />
                  <AnswerPanel snapshot={researchMutation.data} />
                  <EvidencePanel />
                </div>
              </section>
            ) : (
              <EmptyWorkbench />
            )}
          </div>
        ) : null}
      </div>
    </section>
  )
}
