# ADR-0014: Treat PROGRESSES as availability chronology, not supersession

- Status: Accepted
- Date: 2026-08-03

## Context

The M7 corpus has two linear share-repurchase event chains and eight
source-backed `PROGRESSES` relations. It intentionally has no correction,
supersession, cancellation, or field-level conflict labels.

The PRD includes richer version states such as `SUPERSEDED`,
`PARTIALLY_CORRECTED`, and `CONFLICTED`. Applying those labels to the current
corpus would invent semantics that the source artifacts do not prove.

## Decision

1. Add a separate `temporal-as-of-resolution-v1` Config bound to the frozen M7
   Corpus/Batch and M12 retrieval Config.
2. Resolve one event chain by company and event type before Elasticsearch.
3. Partition documents by `published_date <= effective_as_of`.
4. Select the latest eligible document as the current As-Of observation.
5. For progression/comparison questions, include at most the current and prior
   eligible documents in the retrieval hard filter.
6. Traverse only adjacent, evidence-backed `PROGRESSES` edges that are effective
   by the cutoff.
7. Expose timeline availability and roles as `CURRENT`, `PRIOR`, `HISTORICAL`,
   `FILTERED_OUT`, and `FUTURE`.
8. Do not map `PROGRESSES` to `SUPERSEDED`. Earlier filings remain historical
   evidence and may still be applicable to their own publication period.
9. Expose the relation Evidence Block, page, covering Child IDs, rationale, and
   calendar-day granularity.
10. Keep correction, supersession, cancellation, conflict resolution, answer
    generation, Agent tools, and multimodal inference disabled.

## Consequences

- As-Of retrieval can avoid later-document leakage and reduce stale-state
  candidates without overstating version semantics.
- A progression question can inspect current and prior observations plus the
  complete validated path between them.
- The resolver remains deterministic and provider-neutral.
- A future correction corpus requires a new Config, explicit `CorrectionItem`
  labels, and separate conflict/Temporal Eval gates.
- The current JSON-backed corpus is an immutable foundation Adapter; a future
  PostgreSQL implementation must preserve the same domain contract.
