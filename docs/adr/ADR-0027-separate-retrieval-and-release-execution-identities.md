# ADR-0027: Separate frozen retrieval and release execution identities

- Status: Accepted
- Date: 2026-08-08
- Decision owners: AlphaLens project
- Related plan: `docs/plans/M22-unified-eval-security-performance.md`

## Context

The one-time final retrieval holdback executed from committed Git revision
`d5f423e5d3a75a1eaeefc4cf30983a01329dab6a`. Publishing its immutable reports,
composing the 200-Case Unified Eval, and executing performance/security probes
necessarily happen in later revisions. Requiring all reports to claim the
retrieval revision would misidentify the code that actually composed or ran
those later gates. Requiring the final holdback to run again would violate the
sealed-holdback policy.

The initial Unified builder also treated the 144-Case Acceptance report and the
159-Case atomic Final report as disjoint result sets. They are not disjoint:
Final contains every Evidence-bearing Case. Merging them duplicated 144 Cases,
and using both in the retrieval ablation silently double-weighted the
non-final split.

## Decision

1. Preserve the Retrieval Acceptance and Final reports exactly as executed at
   their shared frozen retrieval Git revision.
2. Bind Unified Eval to those reports through their canonical SHA-256
   fingerprints and artifact-ledger entries.
3. Define `UnifiedEvalReport.git_commit` as the release execution revision that
   composes Unified Eval and is also used by Performance and Security
   Acceptance.
4. Require the Unified, Performance, and Security runners to reject any
   uncommitted code or Config change. Only their explicitly named generated
   report files may be dirty during the chained execution.
5. Use the 159-Case atomic Final report as the canonical per-Case retrieval
   source. Use Acceptance only to prove pre-final threshold quality and split
   isolation.
6. Calculate the Unified retrieval ablation from the Final report once; never
   concatenate Acceptance and Final Case results.
7. Do not rerun the sealed final holdback.

## Consequences

### Positive

- every execution claim names the revision that actually ran it;
- the sealed retrieval result remains immutable and does not need to be
  reopened;
- canonical report fingerprints make the two-stage Git identity chain
  auditable;
- Unified Case coverage and retrieval ablations no longer double-count the
  Acceptance split;
- dirty source code can no longer be mislabeled with the current HEAD SHA.

### Negative

- final delivery exposes two intentional Git identities instead of one:
  frozen retrieval execution and release-gate execution;
- generated reports must be produced in a strict order from one release
  revision before they are committed.

## Required execution order

1. Commit all runner, validator, and Config changes.
2. Generate Unified Eval from that clean revision.
3. Run Performance Acceptance while only Unified output is dirty.
4. Run Security Acceptance while only Unified and Performance outputs are
   dirty.
5. Validate the complete chain and then commit the generated reports.
