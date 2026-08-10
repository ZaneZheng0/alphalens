# ADR-0028: M23 release and browser acceptance identity

- Status: Accepted
- Date: 2026-08-08
- Decision owners: AlphaLens project
- Related plan: `docs/plans/M23-product-operations-and-final-delivery.md`

## Context

M22 quality, performance, and security acceptance is immutable evidence from
its own release-execution revision. M23 adds code and evidence for typed
operations, empty-volume Compose startup/restart, browser behavior, final
delivery documents, and the final validator. Requiring M23 to claim the M22 Git
SHA would misidentify the code that actually executes these later gates.

Browser evidence was previously represented only by a proposed JSON shape.
Without a strict writer, manually assembled observations could omit one
viewport, hide console errors, or claim API connectivity without consistent
field validation.

## Decision

1. Preserve the accepted M22 release identity and report fingerprints.
2. Give M23 Operations, empty-volume Compose, and browser acceptance one later
   clean M23 release-execution Git identity.
3. Reject uncommitted source or Config changes during M23 execution; only the
   explicitly named generated M23 reports may be dirty in sequence.
4. Record the M23 Git SHA in all three reports and require exact agreement in
   the final validator.
5. Treat `PARTIAL` as a terminal durable Task state because the Agent Task
   contract defines it as terminal.
6. Require real browser observations for every final route at both desktop
   (`>=1200px`) and mobile (`390px`), with measured document/client widths,
   zero page overflow, zero console errors, and successful API connectivity.
7. Write browser evidence only through
   `scripts/write_m23_browser_acceptance.py`, which validates and canonicalizes
   the measured observations.

## Consequences

- M22 and M23 expose separate, honest execution revisions connected by
  immutable upstream reports.
- Final browser acceptance requires at least 14 observations rather than a
  token desktop/mobile sample.
- Empty-volume refusal-route persistence no longer times out after the valid
  `PARTIAL` terminal state.
- The browser report remains local Compose evidence, not cross-browser or
  production availability evidence.
