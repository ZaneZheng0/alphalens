# ADR-0026: Align final questions with Evidence and metadata-scoped query plans

- Status: Accepted
- Date: 2026-08-08
- Owners: AlphaLens
- Related PRD sections: FR-020, FR-021, FR-024, FR-030, FR-041, FR-071,
  FR-090, FR-091, AC-01, AC-03, AC-05

## Context

After ADR-0025 replaced heading-only Gold labels, a new M22 Smoke run still
showed very low Block-level recall. The remaining defect was not the selected
Qwen embedding or Elasticsearch index. Several generated questions were
broader than their required Evidence:

- a single-document question asked for any repurchase disclosure while the
  label selected one specific amount, share-count, authorization, or remaining-
  capacity fact;
- Agent Cases asked only for excess return even though a filing disclosure was
  also required Evidence;
- multimodal Cases did not identify the Apple, S&P 500, or Dow Jones series;
- temporal Cases evaluated only the first and last claims but required all
  intermediate event-chain Blocks;
- one global query used only company and an upper As-Of bound even when the
  Case already carried an exact filing date or event-chain identity;
- Chinese questions searched an English corpus without a frozen cross-language
  domain expansion.

The final holdback had not been executed. These defects could therefore be
corrected from development and Acceptance diagnostics without observing final-
test outcomes.

## Options considered

### Option A: Count any Child from the correct document as relevant

Rejected. Document-level matching would hide Block-label/query mismatch and
inflate Evidence Recall without proving that the answer-bearing passage was
retrieved.

### Option B: Add the Gold quote, Block ID, or expected answer to each query

Rejected. That is direct label leakage and would make the evaluation
meaningless.

### Option C: Keep one broad query and add an Agent, GraphRAG, or reranker

Rejected. Extra orchestration cannot repair an underspecified question or an
incorrect search scope. It would also violate the approved architecture and the
recorded `NO_RERANKER_PASSED` decision.

### Option D: Align questions to source facts and derive bounded query plans

Selected. Questions are generated from the *kind* of audited source fact, while
runtime filters are derived only from query-visible Dataset and corpus metadata.
No Evidence quote, answer value, Block ID, or Child ID is consulted when
building a query.

## Decision

AlphaLens final retrieval uses the following frozen policy:

1. single-document, Agent, hard-negative, and temporal questions explicitly ask
   for the amount/share-count, authorization/remaining-capacity, cash-funded
   program, correction, or visual series represented by their labels;
2. Agent questions ask for the filing disclosure before requesting the
   deterministic market calculation;
3. answerable multimodal questions identify the exact chart series; unavailable
   visual Cases retain an explicit abstention instruction;
4. temporal expected claims and required Evidence both use the first and last
   event-chain endpoints;
5. a non-temporal query resolves exactly one immutable document from company
   plus filing As-Of and applies its `document_id` as a hard filter; zero or
   multiple matches fail closed;
6. a temporal query resolves the first and last documents from the declared
   event chain, rejects any endpoint after the Case As-Of, runs exactly two
   document-filtered queries, and merges each retrieval lane with balanced RRF;
7. Chinese queries receive the fixed `zh-en-finance-v1` English repurchase,
   correction, or visual expansion. The expansion is constant by category and
   event type and contains no Case-specific answer or Evidence text;
8. BM25 and Dense remain independent lanes. Final fusion uses
   `metadata-profiled-weighted-rrf-v1`, selected only from query-visible plan and
   corpus event metadata:
   - `single_document_lexical_primary`: BM25:Dense `4:1`;
   - `temporal_lexical_primary`: BM25:Dense `1.5:1`;
   - `correction_balanced`: BM25:Dense `1:1`.
   Temporal endpoint queries inside each lane remain balanced `1:1`, and
   reranking remains disabled;
9. every Case result records the query-plan kind, fusion profile, normalized
   retrieval queries, exact document filters, and query count for auditability.
10. the pre-final quality gate is versioned in the retrieval Config and every
    report records its recomputed observations, pass state, and failure codes.
    Frozen Recall@10 floors are Smoke `1.00`, Acceptance `0.90`, held-out
    `0.95`, adversarial `0.50`, Chinese `0.90`, temporal `0.80`, correction
    `0.50`, and final-test `0.90`; RRF zero-hits and Hard-Negative outrank rate
    must both remain zero, and RRF cannot trail the best lane overall or on
    held-out Cases.

The changed questions and temporal labels create new Dataset and sealed-
holdback fingerprints. Corpus, source, DocumentIR, ChunkSet, vector, embedding
Manifest, index Report, physical index, and Alias identities remain unchanged.

## Rationale

This policy makes the evaluation ask the same fact that its Block-level label
represents while preserving a strict no-leakage boundary. Exact document
filters are normal metadata filtering under FR-020, not Gold-Evidence access.
Two temporal endpoint searches prevent one endpoint from crowding out the other
without introducing a graph or Agent architecture. The fixed bilingual
expansion is simple, versioned, deterministic, and explainable in an technical review.

The initial BM25-primary direction was selected from 17 development Smoke Cases:
BM25 Recall@10 was `1.000000`, Dense was `0.764706`, and equal-weight RRF was
`0.941176`; weight `1.5:1.0` restored Smoke Recall@10 to `1.000000`.

A subsequent 144-Case non-final Acceptance run was rejected as diagnostic. It
had zero final-holdback overlap, but showed that one global weight produced five
fusion zero-hits on correction tables and displaced several exact lexical hits.
A bounded comparison over those already-produced non-final rankings selected
the three metadata profiles above: single-document queries need stronger
lexical priority, temporal queries retain hybrid diversity, and correction
tables remain balanced. The diagnostic report was moved under `.tmp`; it is not
an accepted quality result. No final-test Case was executed or used.

The fresh profiled Acceptance observation reached overall Recall@10 `0.951389`,
held-out `0.982759`, Chinese `0.970588`, temporal `0.833333`, adversarial and
correction `0.538462`, with zero RRF zero-hits and zero Hard-Negative outranks.
Thresholds were rounded down to the explicit margins above rather than copied
from observed values. That observation is retained under `.tmp` as threshold-
selection evidence; a clean-commit Acceptance must reproduce the gate after the
threshold contract itself is committed.

## Consequences

### Positive

- Block-level quality measures answer-bearing retrieval rather than document
  discovery or annotation ambiguity;
- query planning fails closed on ambiguous or future document scope;
- Chinese-to-English retrieval behavior is reproducible and inspectable;
- temporal endpoint coverage is balanced before final BM25/Dense fusion;
- plan/event metadata selects a deterministic fusion profile without consulting
  Gold Evidence or result relevance;
- lexical-primary profiles prevent weak Dense ranks from overriding exact
  filing matches, while balanced correction fusion preserves Dense table
  recovery;
- report traces can prove that no Gold quote, answer, Block, or Child identity
  entered query construction.
- threshold claims become machine-checked report data rather than a CLI flag or
  prose-only assertion.

### Negative

- Dataset, holdback, and retrieval-config fingerprints must be re-frozen;
- temporal Cases perform two BM25 and two Dense searches, so local latency must
  be measured rather than assumed equivalent to single-query Cases;
- deterministic domain expansion is narrower than a learned multilingual query
  translator and must not be presented as general cross-language search;
- the three weights are frozen local evaluation policies, not universal ranking
  optima;
- the first non-final Acceptance run is diagnostic-only and must be rerun from
  a clean commit before thresholds are frozen.

### Operational impact

- rerun the complete M21 validator after rebuilding the API/Worker image;
- bind all new M22 reports to a clean Git commit and the new retrieval Config;
- audit Smoke and Acceptance traces before freezing thresholds;
- execute the sealed final holdback exactly once only after that freeze;
- retain `production_approved=false` and `reranker_enabled=false`.

## Revisit when

Revisit if a manually authored Gold Dataset defines independent query intent,
if the corpus becomes multilingual, if filing metadata no longer identifies a
unique immutable document, or if a separately accepted reranker materially
changes the frozen retrieval policy.
