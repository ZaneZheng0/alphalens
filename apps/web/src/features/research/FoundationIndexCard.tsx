import { useQuery } from '@tanstack/react-query'

import { fetchIndexFoundation } from './researchApi'

export function FoundationIndexCard({
  enabled,
}: {
  enabled: boolean
}) {
  const indexQuery = useQuery({
    queryKey: ['qwen-index-foundation'],
    queryFn: fetchIndexFoundation,
    enabled,
  })
  const data = indexQuery.data

  return (
    <section
      className="index-docket"
      data-status={
        indexQuery.isError
          ? 'UNAVAILABLE'
          : (data?.status ?? 'VERIFYING')
      }
      aria-label="Qwen corpus index foundation"
    >
      <div className="index-docket__heading">
        <div>
          <span>M9 / selected-model corpus index</span>
          <strong>
            {indexQuery.isPending
              ? 'VERIFYING'
              : indexQuery.isError
                ? 'UNAVAILABLE'
                : 'QWEN INDEXED'}
          </strong>
        </div>
        {data ? (
          <code>
            {data.artifact.indexReportFingerprint.slice(0, 10)}
          </code>
        ) : null}
      </div>

      {indexQuery.isPending ? (
        <div className="index-docket__pending" aria-live="polite">
          <i />
          <span>
            正在复核 Qwen Vector Artifact、物理索引、文档数与 Alias…
          </span>
        </div>
      ) : null}

      {indexQuery.isError ? (
        <div className="index-docket__error" role="alert">
          <strong>Foundation index unavailable</strong>
          <p>
            M9 报告或 Elasticsearch 实时状态无法交叉验证；不会把模型选型
            结果显示为已发布索引。
          </p>
        </div>
      ) : null}

      {data ? (
        <>
          <div className="index-docket__ledger">
            <div>
              <span>Selected runtime</span>
              <strong>Qwen3 Embedding 0.6B</strong>
              <code>
                {data.model.quantization} ·{' '}
                {data.model.executionProvider}
              </code>
            </div>
            <div>
              <span>Frozen corpus</span>
              <strong>
                {data.source.sourceDocumentCount} filings ·{' '}
                {data.source.indexedChildCount.toLocaleString('en-US')}{' '}
                Children
              </strong>
              <code>
                {data.source.developmentDocumentCount} dev /{' '}
                {data.source.heldOutDocumentCount} held-out
              </code>
            </div>
            <div>
              <span>Search foundation</span>
              <strong>
                {data.runtime.analyzer} · {data.runtime.similarity}
              </strong>
              <code>
                HNSW m={data.runtime.hnswM} · ef=
                {data.runtime.hnswEfConstruction}
              </code>
            </div>
          </div>

          <div
            className="index-docket__chain"
            aria-label="M9 索引发布链"
          >
            <div>
              <span>01</span>
              <strong>10 Filing ChunkSets</strong>
              <small>Hash + ordered Child IDs</small>
            </div>
            <i aria-hidden="true">→</i>
            <div>
              <span>02</span>
              <strong>Qwen QInt8 vectors</strong>
              <small>1,024-d · normalized</small>
            </div>
            <i aria-hidden="true">→</i>
            <div>
              <span>03</span>
              <strong>Immutable HNSW index</strong>
              <small>{data.runtime.indexName}</small>
            </div>
            <i aria-hidden="true">→</i>
            <div data-current>
              <span>04</span>
              <strong>Atomic current Alias</strong>
              <small>{data.runtime.aliasName}</small>
            </div>
          </div>

          <div className="index-docket__checks">
            <span>
              <i aria-hidden="true">✓</i>
              Mapping _meta
            </span>
            <span>
              <i aria-hidden="true">✓</i>
              2,610 exact count
            </span>
            <span>
              <i aria-hidden="true">✓</i>
              Complete Child IDs
            </span>
            <span>
              <i aria-hidden="true">✓</i>
              Alias target
            </span>
          </div>

          <div className="index-docket__boundary">
            <div>
              <span>Index foundation</span>
              <strong>AVAILABLE</strong>
            </div>
            <div>
              <span>Product retrieval</span>
              <strong>DISABLED</strong>
            </div>
            <div>
              <span>Hybrid / RRF</span>
              <strong>M10 SEPARATE</strong>
            </div>
            <div>
              <span>Production approval</span>
              <strong>FALSE</strong>
            </div>
          </div>

          <p className="index-docket__disclosure">
            The selected model now owns a verified corpus index. This is an
            indexing milestone. M10 evaluates the query path separately below;
            neither milestone enables the fixed answer path, reranker, answer
            generation, or production quality.
          </p>
        </>
      ) : null}
    </section>
  )
}
