# ADR-0025: Prefer substantive source Evidence over heading matches

- Status: Accepted
- Date: 2026-08-08
- Owners: AlphaLens
- Related PRD sections: FR-021, FR-024, FR-071, FR-090, FR-091, AC-01, AC-05

## Context

The first M22 Acceptance run exposed a Gold-label defect rather than a search
engine failure. The M21 corpus builder selected the earliest match for a ranked
list of repurchase phrases. SEC tables of contents and isolated section headings
therefore became the stable Evidence anchor for many filings. A retrieved Child
containing the actual amount, share count, authorization, or remaining capacity
was then scored as irrelevant because the label pointed at a heading Block.

The sealed final holdback had not been executed, so the defect could be repaired
without observing or tuning against final-test outcomes.

## Options considered

### Option A: Relax metric matching to any Child from the labelled document

Rejected. This would hide incorrect labels, inflate Recall, and make a document
scope match look like Evidence retrieval.

### Option B: Rewrite questions to target headings

Rejected. Headings do not answer the financial question and would weaken the
technical review and product scenario.

### Option C: Re-select source-owned substantive Blocks and re-freeze identities

Selected. Evidence is recomputed only from the already frozen DocumentIR and
ChunkSet. Executed repurchase amounts/share counts are preferred, followed by
authorization or remaining-capacity disclosures. Contents entries, headings,
cross-references, mortgage/loan repurchases, and repo-accounting homonyms are
penalized or rejected.

## Decision

AlphaLens requires every generated repurchase label to:

1. contain a substantive factual signal rather than only a heading;
2. remain an exact quote from one source Block;
3. be fully covered by at least one indexed Child;
4. prefer the filing's report-period disclosure when several valid Blocks exist;
5. keep the same stable Evidence ID while re-freezing Corpus, Market, Dataset,
   Holdback, Embedding Manifest, Index Report, and physical-index identities.

The repair is an explicit, offline, atomically written migration. It changes no
source bytes, PDF projection, DocumentIR, ChunkSet, vector file, model, or index
content. A new physical index is still published because Mapping metadata binds
the Corpus and Embedding Manifest fingerprints.

## Rationale

This preserves strict Block-level evaluation and makes measured quality reflect
retrieval behavior instead of annotation noise. It also creates a defensible
technical review explanation: labels are stable, source-owned, Child-covered, and
audited before the final holdback rather than corrected by metric relaxation.

## Consequences

### Positive

- 113 of 120 repurchase anchors now point to substantive source disclosures.
- the minimum deterministic Evidence quality score is 277;
- title-only and non-equity homonym regressions fail tests and Dataset creation;
- the sealed final-test Cases remain unseen.

### Negative

- all downstream fingerprints bound to the Corpus must be re-frozen;
- the previous M22 Acceptance report is diagnostic-only and cannot be used as a
  quality result;
- the old physical index remains immutable but is no longer the current Alias.

### Operational impact

- run `scripts/repair_m21_final_evidence.py --write` only on the audited
  defective Corpus fingerprint;
- regenerate Market, Dataset, Holdback, Embedding Manifest, and Index Report;
- publish a new immutable physical index and atomically switch the Alias;
- rerun M21 validation before any M22 Acceptance or final holdback execution.

## Revisit when

Revisit if labels become manually authored with character ranges, if a dedicated
annotation service owns Evidence selection, or if the corpus expands beyond
filings whose repurchase facts can be validated with deterministic source rules.
