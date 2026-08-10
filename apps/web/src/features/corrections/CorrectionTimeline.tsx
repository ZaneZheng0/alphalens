import type {
  CorrectionDocumentTimelineDetail,
  CorrectionRelationDetail,
} from './correctionApi'

interface CorrectionTimelineProps {
  documents: CorrectionDocumentTimelineDetail[]
  relations: CorrectionRelationDetail[]
  requestedAsOf: string
}

export function CorrectionTimeline({
  documents,
  relations,
  requestedAsOf,
}: CorrectionTimelineProps) {
  return (
    <section
      className="correction-timeline"
      aria-label="Correction document timeline"
    >
      <header>
        <div>
          <span>M19 / version tape</span>
          <strong>先冻结当时可见的文档，再判断字段采用哪个值。</strong>
        </div>
        <code>AS-OF {requestedAsOf}</code>
      </header>

      <ol className="correction-timeline__documents">
        {documents.map((document, index) => (
          <li
            data-availability={document.availability}
            data-version={document.versionStatus}
            key={document.documentId}
          >
            <div className="correction-timeline__index">
              {String(index + 1).padStart(2, '0')}
            </div>
            <div className="correction-timeline__document">
              <span>{document.role}</span>
              <strong>{document.title}</strong>
              <dl>
                <div>
                  <dt>Published</dt>
                  <dd>{document.publishedDate}</dd>
                </div>
                <div>
                  <dt>Version</dt>
                  <dd>{document.versionStatus}</dd>
                </div>
              </dl>
            </div>
            <div className="correction-timeline__state">
              <span>{document.availability}</span>
              <small>
                {document.selectedForRetrieval
                  ? 'inside retrieval scope'
                  : 'excluded from evidence'}
              </small>
            </div>
          </li>
        ))}
      </ol>

      <div className="correction-timeline__relations">
        {relations.map((relation) => (
          <article
            data-applied={relation.applied}
            key={relation.relationId}
          >
            <div>
              <span>{relation.relationType}</span>
              <strong>{relation.scope}</strong>
            </div>
            <p>{relation.rationale}</p>
            <code>
              {relation.sourceDocumentId.replace('document_transunion_', '')}
              {' → '}
              {relation.targetDocumentId.replace('document_transunion_', '')}
            </code>
          </article>
        ))}
      </div>
    </section>
  )
}
