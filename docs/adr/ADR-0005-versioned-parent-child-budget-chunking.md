# ADR-0005: Versioned Parent-Child Chunking with Model-Independent Budget Units

- Status: Accepted
- Date: 2026-07-31
- Owners: AlphaLens
- Related PRD sections: 14.2, 27.3, 29, 35.7, 40.1, 48.1

## Context

M3 produces canonical page/block DocumentIR with stable source identity and
coordinates. Retrieval cannot be evaluated safely until context units are:

- deterministic for the same DocumentIR and configuration;
- traceable to stable Blocks and character spans;
- small enough for future retrieval;
- large enough to restore section context;
- explicit about overlap, prefix, and counting semantics.

The PRD selects structure-aware Parent-Child chunking and explicitly postpones
Semantic Chunking, RAPTOR, and Late Chunking. It also keeps two embedding models as
candidates, so there is no approved model tokenizer yet.

## Options considered

### Fixed 500-character windows with large overlap

This is easy to implement but cuts across section/page boundaries, duplicates large
amounts of text, weakens Citation traceability, and hides parser/structure quality
behind overlap.

### Semantic Chunking

Embedding-distance boundaries add model and threshold coupling before retrieval Eval
exists. They are less reproducible across model upgrades and are explicitly listed as
an ablation candidate rather than the core PRD path.

### Select an embedding tokenizer now

This could provide exact token counts for one candidate model, but would make chunk
identity depend on an embedding decision that has not passed domain evaluation. It
would also require a new production dependency outside the current approved runtime.

### Model-independent deterministic budget plus Parent-Child

Use parser Blocks, page coordinates, deterministic heading heuristics, bounded
recursive splitting, and a versioned Unicode budget counter. Keep model-token
exactness explicitly false.

## Decision

Adopt versioned, model-independent Parent-Child chunking for M4.

The chunker:

- consumes only canonical DocumentIR and trusted Manifest metadata;
- removes only repeated coordinate-band boilerplate;
- prefers parser-provided section paths;
- otherwise derives deterministic heading paths;
- creates section Parents and page-local paragraph Children;
- uses recursive fallback for overlong spans;
- applies a small overlap only to forced long-span Child splits;
- emits source Block IDs, character offsets, page identity, and normalized BBoxes;
- creates a deterministic Contextual Prefix from Manifest metadata;
- includes the prefix in contextualized content Hash;
- stores canonical ChunkSet bytes behind an immutable cache key.

`unicode-budget-v1` is used only for boundary budgeting:

- CJK/Kana/Hangul code points count as one unit;
- ASCII alphanumeric runs count as `ceil(length / 4)`;
- visible punctuation and symbols count as one unit;
- whitespace does not count;
- exact model token count is always disclosed as false.

The cache identity is:

```text
DocumentIR SHA-256 + SHA-256(canonical ChunkConfig JSON)
```

Chunk IDs intentionally change when DocumentIR or chunk configuration changes. Gold
labels remain bound to stable Block/Evidence spans.

## Rationale

- Parent-Child separates retrieval granularity from semantic restoration.
- Page-local Children keep Citation and BBox projection straightforward.
- Section Parents prevent a fixed window from mixing unrelated topics.
- Explicit character spans remain stable even when Chunk IDs change.
- Small forced-only overlap avoids systematic index duplication.
- A dependency-free budget counter keeps M4 reproducible without pretending an
  embedding model has already been selected.
- Full-config fingerprints make silent configuration edits invalidate the cache.

## Consequences

### Positive

- ChunkSet bytes are reproducible and content addressed.
- Every retrieval Child can be expanded to one Parent.
- Source coverage, overlap, and boundary violations are directly testable.
- Future embedding experiments can rebuild from the same stable Block spans.
- The frontend can explain chunking before retrieval exists.

### Negative

- Budget units are not exact model tokens.
- Heading detection is deterministic but heuristic because M3 BlockIR does not retain
  font/style hierarchy.
- Table and chart chunking remain incomplete until ArtifactIR is populated.
- Parent/Child IDs change when configuration changes.

### Operational impact

- API and Worker load the same committed ChunkConfig.
- Local and MinIO stores retain immutable ChunkSet JSON outside Git.
- Docker images include chunk configuration.
- The explicit Worker CLI performs chunking; no queue or PostgreSQL job state exists.

## Revisit when

- an embedding model wins domain evaluation;
- parser output includes reliable heading/style hierarchy;
- table and chart Artifacts are materialized;
- a Gold Dataset supports fixed-vs-structured-vs-Parent-Child ablation;
- retrieval index versioning and Elasticsearch aliases are introduced.
