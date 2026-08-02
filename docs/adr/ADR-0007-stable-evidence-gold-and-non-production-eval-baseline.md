# ADR-0007: Bind Gold Labels to Stable Evidence and Separate Eval Plumbing from Model Selection

- Status: Accepted
- Date: 2026-08-02
- Owners: AlphaLens
- Related PRD sections: 11.10, 17.2, 18, 30.1, 46.2, 48.7

## Context

M5 can deterministically embed and publish Child contexts, but its vectors are
explicit infrastructure fixtures with no semantic meaning. The PRD requires a
finance-domain Hard Negative Eval before choosing between BGE-M3 and
Qwen3-Embedding-0.6B.

Several contracts must exist before a model comparison is trustworthy:

- stable labels that survive Chunk configuration changes;
- exact Dataset and corpus identity;
- leakage-aware split rules;
- deterministic Recall, MRR, and NDCG definitions;
- failure slices that expose Hard Negative and language behavior;
- reproducible experiment records;
- frontend-visible disclosure of what was and was not evaluated.

The current corpus has only one public Apple annual report. It cannot support an
honest company- or document-held-out production-selection result.

## Options considered

### Bind Gold labels directly to Chunk IDs

This is simple for one index, but any Chunk size, overlap, contextual-prefix, or
parser experiment changes IDs and invalidates the labels. It would also reward one
specific implementation rather than the underlying evidence.

### Select and run one embedding candidate immediately

This produces a demo quickly, but adds a large model runtime before Dataset, metric,
and leakage contracts are stable. Results on one tuned development document would
be easy to overstate.

### Use the M5 deterministic fixture vectors as an Eval baseline

This would exercise the vector query path, but the vectors are content hashes rather
than semantic representations. Reporting Recall or NDCG from them would create a
misleading quality signal.

### Build only Dataset schemas and postpone all execution

This avoids misleading metrics, but leaves metric implementation, ranking adapters,
report identity, failure slicing, API projection, and frontend handling untested.

### Use stable evidence labels plus a clearly non-production lexical smoke baseline

Validate the complete Eval pipeline with deterministic BM25-style ranking, while
keeping candidate models and production claims gated.

## Decision

Adopt two boundaries.

### Stable Gold evidence

Gold labels bind to:

```text
document_id
block_id
page_index / page_number
exact character range
exact evidence span
```

A retrieved Child receives credit only if one of its source spans fully contains the
Gold range. Chunk IDs remain run outputs, not annotation identities.

Hard Negatives use the same stable coordinate contract and include an explicit
confusion type and human rationale. Artifact validation also rejects a Hard Negative
when it shares any current covering Child with an Evidence ID it is annotated as
confusable with; otherwise the retriever could not rank the positive and negative
independently.

### Eval foundation before model selection

Commit a 20-case, single-document, development-only finance Dataset and a
deterministic lexical BM25 smoke baseline.

The Dataset is:

```text
available = true
status = FOUNDATION_DEVELOPMENT_ONLY
selection_eligible = false
```

The embedding candidate gate remains:

```text
selection_status = PENDING_HARD_NEGATIVE_EVAL
production_candidate_evaluation_completed = false
selected_candidate_id = null
```

The lexical report is always marked:

```text
purpose = PIPELINE_SMOKE
production_retriever = false
semantic_model_used = false
production_candidate_models_evaluated = false
retrieval_quality_claimable = false
```

## Metric semantics

- Recall@K is the fraction of unique required evidence labels covered in the top K.
- MRR is the reciprocal rank of the first result that covers any required evidence.
- NDCG@K assigns each result the maximum committed grade among newly covered
  evidence labels; labels cannot grant duplicate credit to later results.
- Aggregate values are macro averages over all cases, including zero-result failures.
- A Hard Negative outranks the positive when the negative is returned and its first
  matching result appears before the first relevant result, including when the
  negative is returned but no relevant result is returned.

These definitions are deterministic and independent of model providers.

## Split policy

The initial Dataset uses only the `development` split because all cases originate
from one company and one document. The validator rejects leakage and near-duplicate
groups that cross splits, enabling later held-out corpora without changing the
contract.

The current Dataset must not be described as a production test set or as the PRD's
eventual 200-case Gold Dataset.

## Rationale

- Stable Block spans preserve labels across Parent-Child experiments.
- Exact source and artifact Hashes make Dataset drift observable.
- Hard Negative annotations make ranking failures explainable rather than merely
  numerical.
- Child-separation validation prevents a nominal Hard Negative from collapsing into
  the same retrieval unit as its positive Evidence.
- A lexical baseline verifies plumbing without pretending fixture vectors are
  semantic.
- English and Chinese slices demonstrate where lexical matching does and does not
  work.
- Separating Dataset readiness from selection eligibility prevents a 20-case
  single-document development set from approving a production model.
- The same Eval runner can later host model-specific Adapters behind explicit
  dependency and revision approval.

## Consequences

### Positive

- Chunk experiments can reuse the same labels.
- Metrics and failure records are deterministic and testable without model calls.
- Candidate-model experiments gain a fixed comparison harness.
- The API and frontend can expose evidence, split, and claim boundaries.
- technical review discussion can cover leakage, Hard Negatives, metric semantics, and
  experiment identity with running code.

### Negative

- Manual evidence annotation is slower than labeling Chunk IDs.
- One annual report does not provide a valid held-out selection benchmark.
- Character-range labels must be migrated if the parser changes Block text.
- Lexical BM25 is intentionally weak for Chinese-to-English retrieval.
- The committed run report adds a generated artifact that must stay synchronized
  with Dataset and corpus identities.

### Operational impact

- `alphalens-eval` becomes a real workspace package used by the API.
- API images include committed `data/eval` assets.
- Eval execution remains an explicit local CLI; the API is read-only.
- No large model dependency, network call, or GPU requirement is added.

## Revisit when

- at least two companies, multiple documents, and event chains support leakage-safe
  held-out and adversarial splits;
- candidate model and tokenizer revisions are approved and pinned;
- BGE-M3 and Qwen3-Embedding-0.6B are run through the same Dataset;
- the Dataset is large enough for production-candidate selection;
- Hybrid Retrieval, RRF, or reranking needs additional metrics;
- parser changes require stable-label migration tooling;
- PostgreSQL experiment history or remote Eval workers become necessary.
