# ADR-0022: Final corpus source projection and isolated holdback

- Status: Accepted
- Date: 2026-08-05
- Decision owners: AlphaLens project
- Related plan: `docs/plans/M21-final-corpus-and-isolated-split.md`

## Context

M0-M20 prove a strong but bounded two-company retrieval foundation plus one
three-document correction chain. The PRD requires a materially larger corpus,
multiple industries, event/correction chains, an untouched final set, market
calculations, and an independent final index.

Most scaled filings are available as official SEC Inline XBRL HTML rather than
a stable official PDF. The existing parser, citation coordinates, PDF.js
viewer, and multimodal evidence contracts are PDF-oriented. Replacing the
source truth with an arbitrary third-party PDF would weaken provenance, while
rebuilding the product around browser-rendered HTML during M21 would change too
many frozen boundaries.

## Decision

1. Preserve exact official SEC Inline XBRL HTML bytes as the source identity.
2. Produce a deterministic, versioned PyMuPDF PDF projection solely as a viewer
   and parser artifact.
3. Record source HTML and viewer PDF hashes independently in every final
   document identity.
4. Reuse the accepted PyMuPDF DocumentIR and Parent-Child contracts against the
   viewer projection without mutating historical document identities.
5. Assign each company to exactly one of development, held-out, final-test, or
   adversarial; every event chain inherits that company split.
6. Seal the final-test Case IDs outside Smoke, ablation, gate, and threshold
   inputs.
7. Reuse the selected M8 Qwen runtime, but publish the scaled vectors into a new
   immutable physical index and `alphalens_final_corpus_current` Alias.
8. Reuse the ten historical Apple/NVIDIA vector artifacts instead of
   re-embedding them only when the complete cache identity validates against
   the same selected candidate, runtime, ChunkSet, ordered Child IDs, and
   normalized float32 shape.
9. Keep explicit source acquisition networked and keep runtime Agent execution
   network-disabled.

## Consequences

### Positive

- source provenance remains official and byte-verifiable;
- the existing PDF citation UX can operate over all 123 documents;
- company and event-chain leakage can be rejected structurally;
- final-test tuning prohibition is an artifact invariant rather than a README
  promise;
- historical M7-M20 corpora, vectors, indexes, and Aliases remain unchanged.
- unchanged historical vector bytes are not duplicated or recomputed merely to
  appear as new work.

### Negative

- a projected page layout may differ from the SEC browser presentation;
- source and viewer identities must both be carried through the system;
- rebuilding the complete ignored raw corpus requires an explicit public-source
  acquisition run;
- selected-Qwen CPU vector publication over 58,269 Children is intentionally
  expensive;
- the generated 200-Case expansion is not equivalent to 200 manual labels.

## Rejected alternatives

- **Third-party filing PDFs:** rejected because provenance and byte stability
  would no longer be owned by the official source.
- **Treat projected PDFs as official files:** rejected as a false capability
  claim.
- **Random document split:** rejected because company and event-chain leakage
  would inflate retrieval and temporal metrics.
- **Reuse the M9 Alias:** rejected because a scaled final corpus must not mutate
  the accepted 10-filing foundation.
- **Tune on the final holdback:** rejected because it destroys the only
  untouched acceptance boundary.
- **Fixture/hash embeddings for scale:** rejected because M21 explicitly binds
  the final index to the selected Qwen runtime.
