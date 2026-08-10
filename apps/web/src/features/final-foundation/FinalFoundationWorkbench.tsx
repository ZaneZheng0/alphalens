import { useQuery } from '@tanstack/react-query'
import { type CSSProperties, useEffect } from 'react'

import {
  fetchFinalCorpusFoundation,
  fetchFinalEvaluationFoundation,
  FinalFoundationApiError,
} from './finalFoundationApi'
import { useLocale } from '../../app/localeContext'

const SPLIT_LABELS: Record<string, string> = {
  development: 'Development',
  held_out: 'Held-out',
  final_test: 'Final holdback',
  adversarial: 'Adversarial',
}

export function FinalFoundationWorkbench() {
  const { text } = useLocale()
  const corpusQuery = useQuery({
    queryKey: ['final-corpus-foundation'],
    queryFn: fetchFinalCorpusFoundation,
    retry: false,
    staleTime: Number.POSITIVE_INFINITY,
  })
  const evaluationQuery = useQuery({
    queryKey: ['final-evaluation-foundation'],
    queryFn: fetchFinalEvaluationFoundation,
    retry: false,
    staleTime: Number.POSITIVE_INFINITY,
  })

  useEffect(() => {
    document.title = 'AlphaLens · Final Corpus Ledger'
    return () => {
      document.title = 'AlphaLens · Evidence Research Workbench'
    }
  }, [])

  const isLoading = corpusQuery.isLoading || evaluationQuery.isLoading
  const error = corpusQuery.error ?? evaluationQuery.error
  const errorMessage = error
    ? error instanceof FinalFoundationApiError
      ? error.code === 'admin_session_required'
        ? text(
            error.message,
            'This Debug, Eval, or Operations capability requires a local Admin session.',
          )
        : text(
            error.message,
            'The final corpus, vector manifest, or live index could not be verified.',
          )
      : text(
          'M21 最终基础无法读取，请先完成 Corpus → Market → Dataset → Index 构建。',
          'The M21 foundation is unavailable. Complete Corpus → Market → Dataset → Index in order.',
        )
    : null

  return (
    <div className="final-foundation-workbench">
      <section className="final-foundation-hero" aria-labelledby="final-foundation-title">
        <div className="final-foundation-hero__thesis">
          <p className="eyebrow">M21 / final corpus + isolated split</p>
          <h1 id="final-foundation-title">
            {text('把最终语料封进', 'Seal the final corpus into')}
            <span>{text('四个不能串线的审计舱。', ' four isolated audit chambers.')}</span>
          </h1>
          <p>
            {text(
              '这里不展示“更多 PDF”这种规模口号，而是展示每家公司、事件链、行情标签和最终 Holdback 是否真的共享同一套不可变身份。Final Test 有答案，但在最终验收前没有调参入口。',
              'This is not a scale dashboard. It verifies whether company splits, event chains, market labels, and Final Holdback share immutable identities. Final Test answers exist, but tuning is locked before acceptance.',
            )}
          </p>
        </div>

        <div className="final-foundation-hero__ledger" aria-label="M21 identity ledger">
          <div>
            <span>Companies</span>
            <strong>{corpusQuery.data?.corpus.companyCount ?? '—'}</strong>
          </div>
          <div>
            <span>Documents</span>
            <strong>{corpusQuery.data?.corpus.documentCount ?? '—'}</strong>
          </div>
          <div>
            <span>Gold Cases</span>
            <strong>{evaluationQuery.data?.dataset.caseCount ?? '—'}</strong>
          </div>
          <div data-sealed="true">
            <span>Final holdback</span>
            <strong>{evaluationQuery.data?.dataset.finalHoldbackCaseCount ?? '—'}</strong>
            <small>SEALED · NO TUNING</small>
          </div>
        </div>
      </section>

      {isLoading ? <FinalFoundationLoading /> : null}
      {errorMessage ? <FinalFoundationError message={errorMessage} /> : null}

      {corpusQuery.data && evaluationQuery.data ? (
        <FinalFoundationDocket
          corpus={corpusQuery.data}
          evaluation={evaluationQuery.data}
        />
      ) : null}
    </div>
  )
}

function FinalFoundationDocket({
  corpus,
  evaluation,
}: {
  corpus: Awaited<ReturnType<typeof fetchFinalCorpusFoundation>>
  evaluation: Awaited<ReturnType<typeof fetchFinalEvaluationFoundation>>
}) {
  const { text } = useLocale()
  return (
    <div className="final-foundation-docket">
      <section className="split-vault" aria-label="Final split isolation vault">
        <header>
          <div>
            <span>Company + event-chain isolation</span>
            <strong>
              {text(
                '同一家公司只属于一个舱；同一条事件链不能跨舱。',
                'Each company belongs to one chamber; event chains never cross splits.',
              )}
            </strong>
          </div>
          <code>{shortHash(corpus.corpus.fingerprint)}</code>
        </header>

        <div className="split-vault__chambers">
          {corpus.splits.map((split) => (
            <article
              data-sealed={split.split === 'final_test'}
              data-split={split.split}
              key={split.split}
              aria-label={`${SPLIT_LABELS[split.split]} split`}
            >
              <div className="split-vault__seal">
                <span>{SPLIT_LABELS[split.split]}</span>
                <code>{split.tuningAllowed ? 'TUNING OPEN' : 'TUNING LOCKED'}</code>
              </div>
              <strong>{split.companyCount} companies</strong>
              <dl>
                <div>
                  <dt>Documents</dt>
                  <dd>{split.documentCount}</dd>
                </div>
                <div>
                  <dt>Event chains</dt>
                  <dd>{split.eventChainCount}</dd>
                </div>
                <div>
                  <dt>Gold Cases</dt>
                  <dd>{split.caseCount}</dd>
                </div>
              </dl>
              {split.split === 'final_test' ? (
                <p>
                  {text(
                    '只在最终接受测试时解封；不会进入 Smoke、Ablation 或阈值选择。',
                    'Opened only for final acceptance; excluded from Smoke, Ablation, and threshold selection.',
                  )}
                </p>
              ) : null}
            </article>
          ))}
        </div>
      </section>

      <section className="final-foundation-grid">
        <article className="final-source-composition">
          <header>
            <span>Source / viewer boundary</span>
            <strong>{text('官方源与阅读投影分开记账', 'Source and viewer projections are tracked separately')}</strong>
          </header>
          <div className="final-source-composition__bars">
            <SourceBar
              count={corpus.sourceBoundary.secHtmlDocumentCount}
              label="Official SEC HTML"
              total={corpus.corpus.documentCount}
            />
            <SourceBar
              count={corpus.sourceBoundary.legacyOfficialPdfCount}
              label="Frozen official PDF"
              total={corpus.corpus.documentCount}
            />
            <SourceBar
              count={corpus.sourceBoundary.correctionPdfCount}
              label="Correction PDF"
              total={corpus.corpus.documentCount}
            />
          </div>
          <p>
            {text(
              'SEC Inline XBRL HTML 保留为来源真相；PyMuPDF PDF 只负责统一阅读器和坐标，不冒充上游原文。',
              'SEC Inline XBRL HTML remains the source of truth; the PyMuPDF PDF is only a reader and coordinate projection.',
            )}
          </p>
        </article>

        <article className="final-index-ledger">
          <header>
            <span>Selected Qwen index</span>
            <strong>{corpus.index.aliasName}</strong>
          </header>
          <dl>
            <div>
              <dt>Physical index</dt>
              <dd>{corpus.index.indexName}</dd>
            </div>
            <div>
              <dt>Indexed Children</dt>
              <dd>{formatNumber(corpus.index.indexedChildCount)}</dd>
            </div>
            <div>
              <dt>Runtime</dt>
              <dd>Elasticsearch {corpus.index.engineVersion}</dd>
            </div>
            <div>
              <dt>Analyzer</dt>
              <dd>{corpus.index.analyzer}</dd>
            </div>
          </dl>
          <div className="final-index-ledger__checks">
            <span>Mapping meta verified</span>
            <span>Live count verified</span>
            <span>Alias target verified</span>
          </div>
        </article>
      </section>

      <section className="final-eval-ledger" aria-label="Final evaluation data ledger">
        <header>
          <div>
            <span>200 stable-Evidence Cases</span>
            <strong>
              {text(
                '每种能力单独记账，不用一个平均分掩盖失败。',
                'Each capability gets its own ledger; one average cannot hide failures.',
              )}
            </strong>
          </div>
          <code>{shortHash(evaluation.dataset.fingerprint)}</code>
        </header>
        <div className="final-eval-ledger__body">
          <div className="final-category-list">
            {evaluation.dataset.categories.map((category) => (
              <div key={category.label}>
                <span>{humanize(category.label)}</span>
                <strong>{category.count}</strong>
              </div>
            ))}
          </div>
          <div className="final-market-ticket">
            <span>Market calculation ticket</span>
            <strong>{evaluation.market.calculationCount} resolved Cases</strong>
            <p>
              {evaluation.market.companyCount} companies ·{' '}
              {evaluation.market.benchmarkSymbols.join(' / ')} ·{' '}
              {evaluation.market.rawSnapshotCount} frozen provider responses
            </p>
            <dl>
              <div>
                <dt>Calendar</dt>
                <dd>{evaluation.market.calendarCode}</dd>
              </div>
              <div>
                <dt>Method</dt>
                <dd>first aligned close ≥ event date</dd>
              </div>
              <div>
                <dt>Runtime network</dt>
                <dd>disabled</dd>
              </div>
            </dl>
          </div>
        </div>
      </section>

      <section className="final-boundary-strip" aria-label="M21 capability boundary">
        <div>
          <span>M21 accepted foundation</span>
          <strong>Corpus + Market + Dataset + Qwen Index</strong>
        </div>
        <div>
          <span>Still pending</span>
          <strong>M22 unified Eval / Security / Performance</strong>
        </div>
        <div data-status="off">
          <span>Production approval</span>
          <strong>FALSE</strong>
        </div>
      </section>
    </div>
  )
}

function SourceBar({
  count,
  label,
  total,
}: {
  count: number
  label: string
  total: number
}) {
  return (
    <div>
      <span>
        {label}
        <strong>{count}</strong>
      </span>
      <i style={{ '--source-width': `${(count / total) * 100}%` } as CSSProperties} />
    </div>
  )
}

function FinalFoundationLoading() {
  const { text } = useLocale()
  return (
    <section className="final-foundation-state" aria-label="Final foundation loading">
      <span>VERIFYING IMMUTABLE IDENTITIES</span>
      <strong>
        {text(
          '正在核对 123 份文档、200 条 Case、35 个行情标签和实时 Alias…',
          'Verifying 123 documents, 200 Cases, 35 market labels, and the live Alias…',
        )}
      </strong>
    </section>
  )
}

function FinalFoundationError({ message }: { message: string }) {
  const { text } = useLocale()
  return (
    <section className="final-foundation-state" data-state="error" role="alert">
      <span>FOUNDATION UNAVAILABLE</span>
      <strong>{message}</strong>
      <p>
        {text(
          '按顺序执行 Final Corpus、Final Market、Final Dataset 和 Final Index；缺失任何一层都不会显示 READY。',
          'Run Final Corpus, Final Market, Final Dataset, and Final Index in order; READY stays hidden if any layer is missing.',
        )}
      </p>
    </section>
  )
}

function shortHash(value: string) {
  return `${value.slice(0, 10)}…${value.slice(-8)}`
}

function formatNumber(value: number) {
  return new Intl.NumberFormat('en-US').format(value)
}

function humanize(value: string) {
  return value.replaceAll('_', ' ')
}
