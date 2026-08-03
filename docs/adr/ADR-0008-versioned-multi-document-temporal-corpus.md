# ADR-0008: Version the Multi-Document Temporal Corpus Separately from Model Selection

- Status: Accepted
- Date: 2026-08-03
- Owners: AlphaLens
- Related PRD sections: 8.1, 18, 27, 29, 33, 46.3

## Context

M6 proves stable labels and retrieval-Eval plumbing on one Apple annual report. That
is insufficient for:

- company-held-out model selection;
- event-chain leakage control;
- As-Of or progress semantics;
- production retrieval quality claims.

The next step also introduces 10-Q filings, while the existing
`parent-child-v1` configuration explicitly supports only 10-K documents. Editing
that configuration in place would silently invalidate M4–M6 artifact identities.

The approved production embedding candidates require a large runtime and model
download boundary that has not been explicitly approved for this repository.

## Options considered

### Tune candidate models on the current Apple development Dataset

This is fast but creates a single-company, single-document result with no honest
generalization claim.

### Add model dependencies and corpus expansion in one milestone

This makes failures difficult to attribute. Dataset leakage, document parsing,
model runtime, and retrieval quality would change simultaneously.

### Change `parent-child-v1` to support 10-Q

This is a silent configuration mutation. Existing ChunkSet, EmbeddingSet, index,
Dataset, and Eval identities depend on the exact v1 bytes.

### Create a versioned corpus and filing-specific ChunkConfig before model selection

Freeze documents, relations, splits, and stable labels first. Evaluate large models
later against unchanged held-out inputs.

## Decision

Adopt a separate M7 temporal corpus foundation:

```text
Apple: 6 filings → development
NVIDIA: 4 filings → held_out
```

Commit:

- one immutable Manifest per filing;
- one canonical Temporal Corpus Manifest;
- explicit CorporateEvent and DocumentRelation metadata;
- `parent-child-filings-v2` for 10-K and 10-Q;
- a deterministic batch acquisition/parse/chunk report;
- a multi-document stable-evidence Dataset.

Keep:

```text
production_candidate_selection_eligible = false
production_candidate_models_evaluated = false
selected_candidate_id = null
```

No model runtime or weights are added in this decision.

## Temporal relation semantics

M7 uses `PROGRESSES` when a later periodic filing reports a later state of the same
share-repurchase program.

`PROGRESSES` requires:

- distinct source and target documents;
- the same company;
- the same corpus split;
- a strictly later publication date for the source document;
- both documents to belong to the same CorporateEvent chain.

M7 does not use `CORRECTS`, `SUPERSEDES`, or `CANCELS` without a real filing whose
content supports that relation.

## Split semantics

The company is the minimum isolation unit:

- every Apple document and Apple event remains in development;
- every NVIDIA document and NVIDIA event remains in held-out;
- no relation crosses splits;
- held-out cases are committed but excluded from tuning decisions.

An adversarial split is deferred rather than fabricated from the same two companies.

## Consequences

### Positive

- model selection later receives a real company-held-out corpus;
- event-chain leakage is testable before retrieval tuning;
- historical v1 artifacts remain reproducible;
- 10-Q support is explicit and versioned;
- source acquisition and parsing failures are separated from model failures;
- technical review discussion gains a concrete reason for splitting corpus readiness from
  model selection.

### Negative

- M7 still does not produce production Dense Retrieval;
- ten PDFs increase local and MinIO storage and verification time;
- stable labels require additional manual annotation;
- a two-company corpus is still smaller than the PRD's final 8–12-company target;
- adversarial and correction cases remain incomplete.

## Revisit when

- a third isolated company or event chain supports an adversarial partition;
- a real correction filing supports `CORRECTS` and `CorrectionItem`;
- the large model runtime boundary is explicitly approved;
- candidate model and tokenizer revisions can be pinned and evaluated;
- PostgreSQL becomes the authoritative runtime store for events and relations.
