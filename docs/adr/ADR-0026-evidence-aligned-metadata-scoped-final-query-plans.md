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
7. Chinese queries receive the fixed `zh-en-finance-v1` English repurchase, correction, or
   visual expansion. The expansion is constant by category and contains no
   Case-specific answer or Evidence text;
8. BM25 and Dense remain independent lanes. Development Smoke showed that
   equal-weight fusion allowed Dense noise to displace exact lexical Evidence,
   so final fusion uses `bm25-primary-weighted-rrf-v1` with BM25:Dense weights
   `1.5:1.0`; temporal endpoint queries remain balanced `1:1`. Reranking remains
   disabled;
9. every Case result records the query-plan kind, normalized retrieval queries,
   exact document filters, and query count for auditability.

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

The final lane weight was selected only from the 17 development Smoke Cases.
BM25 Recall@10 was `1.000000`, Dense was `0.764706`, and equal-weight RRF was
`0.941176`; the smallest evaluated BM25 weight that restored complete Smoke
Recall@10 was `1.5`. Acceptance and final-test Cases were not used for this
choice.

## Consequences

### Positive

- Block-level quality measures answer-bearing retrieval rather than document
  discovery or annotation ambiguity;
- query planning fails closed on ambiguous or future document scope;
- Chinese-to-English retrieval behavior is reproducible and inspectable;
- temporal endpoint coverage is balanced before final BM25/Dense fusion;
- the BM25-primary final fusion prevents weaker Dense ranks from overriding
  exact lexical Evidence on the development Smoke set;
- report traces can prove that no Gold quote, answer, Block, or Child identity
  entered query construction.

### Negative

- Dataset, holdback, and retrieval-config fingerprints must be re-frozen;
- temporal Cases perform two BM25 and two Dense searches, so local latency must
  be measured rather than assumed equivalent to single-query Cases;
- deterministic domain expansion is narrower than a learned multilingual query
  translator and must not be presented as general cross-language search.
- the `1.5:1.0` weight is a frozen local evaluation policy, not a universal
  ranking optimum.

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
