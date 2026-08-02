import { useMutation, useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'

import {
  fetchCitationDetail,
  fetchDocumentChunks,
  fetchDocumentIndex,
  fetchDocumentParse,
  ResearchApiError,
  runFixtureResearch,
  SUPPORTED_RESEARCH_QUERY,
  type ResearchTaskSnapshot,
} from './researchApi'
import { useResearchWorkspaceStore } from './researchStore'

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
                  <span>Production candidate gate</span>
                  <strong>
                    {indexQuery.data.candidateGate.selectionStatus}
                  </strong>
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
                  Deterministic infrastructure vectors · production model not
                  selected · no semantic or retrieval quality eval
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
            M5 已验证 Fixture Embedding 缓存与版本化 Elasticsearch
            索引发布；生产 Embedding、Hybrid Retrieval、Reranker、PDF.js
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
      <span className="empty-index">M5</span>
      <div>
        <h2>先证明索引可以安全发布，再讨论检索效果。</h2>
        <p>
          运行上方固定问题后，页面会展示确定性 Trace、结构化 Claim、
          服务端 Citation、来源快照、DocumentIR 与 Parent-Child
          ChunkSet，以及 Fixture Embedding 与 Elasticsearch Alias
          状态。不会执行产品检索或模型调用。
        </p>
      </div>
    </section>
  )
}

export function ResearchWorkbench() {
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

  return (
    <>
      <section className="query-console" aria-labelledby="research-title">
        <div className="query-intro">
          <p className="eyebrow">M5 / index publication foundation</p>
          <h1 id="research-title">
            一条结论，
            <span>一条可检查的证据链。</span>
          </h1>
          <p>
            当前阶段只运行 Apple 2024 Form 10-K 的固定公开文档
            Fixture，并用 Manifest、SHA-256、精确 Parser 与 ChunkConfig
            固定证据链，再用非语义 Fixture Vector 验证版本化索引发布。
          </p>
        </div>

        <form className="query-form" onSubmit={handleSubmit}>
          <label htmlFor="research-query">研究问题</label>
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
              <span>1 document</span>
              <span>SHA-256 verified</span>
              <span>DocumentIR parsed</span>
              <span>Parent-Child chunked</span>
              <span>Fixture vectors</span>
              <span>Versioned ES index</span>
              <span>No retrieval</span>
              <span>No model</span>
            </div>
            <button
              className="run-button"
              disabled={researchMutation.isPending || query.trim().length === 0}
              type="submit"
            >
              {researchMutation.isPending ? '正在组装证据…' : '运行固定研究切片'}
            </button>
          </div>

          {requestErrorMessage ? (
            <div className="query-error" role="alert">
              <div>
                <strong>研究切片未完成</strong>
                <p>{requestErrorMessage}</p>
              </div>
              {supportedQuery ? (
                <button
                  onClick={() => {
                    setQuery(supportedQuery)
                  }}
                  type="button"
                >
                  恢复支持的问题
                </button>
              ) : null}
            </div>
          ) : null}
        </form>
      </section>

      {researchMutation.data ? (
        <section className="research-result" aria-label="研究结果">
          <div className="result-strip">
            <span className="result-status">
              <i aria-hidden="true" />
              Task completed
            </span>
            <span>
              Retrieval:{' '}
              {researchMutation.data.execution.retrievalPerformed
                ? 'performed'
                : 'not performed'}
            </span>
            <span>
              Model:{' '}
              {researchMutation.data.execution.modelCalled
                ? 'called'
                : 'not called'}
            </span>
            <code>{researchMutation.data.route}</code>
          </div>

          <div className="workbench-grid">
            <TraceLedger snapshot={researchMutation.data} />
            <AnswerPanel snapshot={researchMutation.data} />
            <EvidencePanel />
          </div>
        </section>
      ) : (
        <EmptyWorkbench />
      )}
    </>
  )
}
