# M4 Plan: Deterministic Parent-Child Chunking

- Status: Complete
- Date: 2026-07-31
- Branch: `feature/m4-parent-child-chunking`
- Base branch: `feature/m3-document-ir`
- Related PRD sections: 14.2, 27.3, 29, 35.7, 40.1, 48.1

## Objective

Consume only the canonical M3 DocumentIR and produce deterministic, versioned
parent-child context units:

```text
canonical DocumentIR
→ deterministic boilerplate filtering
→ existing section path or heading heuristic
→ section-aware parent boundaries
→ page-local paragraph children
→ recursive long-block fallback
→ overlap only for forced long-block splits
→ deterministic contextual prefix
→ canonical immutable ChunkSet
```

M4 proves chunk identity, source coverage, Parent-Child linkage, context-prefix
reproducibility, and citation traceability. It does not add embeddings, Elasticsearch,
retrieval scores, reranking, or model calls.

## Architecture boundary

### Shared core

- Strict versioned `ChunkConfig`.
- A model-independent deterministic budget tokenizer.
- Frozen contracts for:
  - source character spans;
  - Parent context units;
  - Child retrieval units;
  - page-local normalized rectangles;
  - ChunkSet metrics and identity.
- Canonical UTF-8 JSON serialization without runtime timestamps.
- A separate `ChunkSetStore` protocol with local filesystem and MinIO adapters.

### Worker

- Accepts a safe Manifest filename, never a path or URL.
- Resolves the exact DocumentIR from:

```text
source SHA-256 + parser fingerprint
```

- Rejects missing, corrupt, or identity-conflicting DocumentIR.
- Loads one committed chunk configuration.
- Writes ChunkSet with cache identity:

```text
DocumentIR SHA-256 + Chunk Config fingerprint
```

- Returns `STORED` or `ALREADY_PRESENT`.

### API

- Exposes compact chunk metadata by server-owned `document_id`.
- Reports source, parse, and chunk availability separately.
- Does not return the complete ChunkSet or internal object key.
- Clearly discloses that M4 budget units are not exact model tokens.

### Frontend

- Adds a compact Context Units audit card below the DocumentIR card.
- Shows Parent count, Child count, maximum Child budget, prefix version, and strategy.
- Keeps `No retrieval` and `No model` visible.
- Does not display retrieval quality claims before a Gold Dataset exists.

## Why no model tokenizer in M4

The PRD keeps BGE-M3 and Qwen3-Embedding as candidates. Selecting either tokenizer now
would silently couple chunk boundaries to an embedding choice that has not passed
evaluation.

M4 therefore uses `unicode-budget-v1`:

- CJK, Kana, and Hangul characters count as one budget unit;
- ASCII alphanumeric runs count as `ceil(length / 4)`;
- visible punctuation and symbols count as one unit;
- whitespace is a separator and does not count;
- the output is deterministic and dependency-free;
- `exact_model_tokens` is always `false`.

This is a chunk-boundary budget, not a claim about a future model's exact token count.
When the embedding model is selected, its tokenizer must be introduced through a new
chunk configuration and measured as a separate experiment.

## Chunk profile

M4 supports the Apple `10-K` fixture as an annual-report profile:

```text
Child target: 520 budget units
Child max:    700 budget units
Parent target: 1,600 budget units
Parent max:    2,500 budget units
Forced overlap: 48 budget units
```

Small section tails remain small rather than crossing a trusted section boundary just
to satisfy the target.

## Structure strategy

Priority:

1. use non-empty parser-provided `section_path`;
2. otherwise detect deterministic headings;
3. otherwise retain the current section;
4. use `Front matter` before the first heading.

Heading candidates:

- are outside repeated header/footer boilerplate;
- contain at most two lines, 120 characters, 18 words, and 40 budget units;
- are always accepted for `PART ...` and `Item N...`;
- otherwise require a following substantial text block;
- do not use an LLM or embedding similarity.

Heading detection is a deterministic fallback, not semantic document understanding.

## Boilerplate strategy

- Inspect only committed top/bottom coordinate bands.
- Normalize whitespace, case, and digits for matching.
- Require meaningful alphabetic content.
- Remove a pattern only when it appears on at least three distinct pages.
- Record every excluded Block ID and excluded count.
- Never silently delete body text.

## Parent and Child rules

### Parent

- Never crosses a derived section boundary.
- May span multiple pages.
- Recursively splits only when a section or Block exceeds the configured Parent max.
- Contains ordered source spans without overlap.
- Lists all linked Child IDs.

### Child

- Never crosses a page boundary.
- Never crosses a Parent boundary.
- Merges adjacent paragraph Blocks up to the configured target/max.
- Uses overlap only when one long source span is forcibly split.
- Preserves source `block_id`, character start/end, page identity, and BBox.
- Stores deterministic contextual prefix and contextualized content Hash.

## Stable identity

Chunk config fingerprint:

```text
SHA-256(canonical full ChunkConfig JSON)
```

ChunkSet object key:

```text
documents/{document_id}/derived/chunk-set/
  {document_ir_sha256}/{chunk_config_fingerprint}.json
```

Parent and Child IDs hash:

```text
DocumentIR SHA-256
+ Chunk Config fingerprint
+ node level
+ deterministic ordinal
+ content/source identity
```

Gold Dataset labels must continue to bind stable Block/Evidence spans rather than
configuration-dependent Chunk IDs.

## Contextual prefix

Each Child receives:

```text
公司：{company_name}
文档：{title}
发布日期：{published_date}
章节：{section_path}
内容：
```

Rules:

- generated only from trusted Manifest metadata and deterministic section path;
- versioned independently;
- included in the contextualized content Hash;
- never generated or summarized by an LLM.

## Required metrics

- included/excluded text Block count;
- ignored image Block count;
- Parent and Child count;
- recursive split count;
- forced-overlap Child count;
- min/average/max Parent budget;
- min/average/max Child budget;
- undersized Child count;
- represented source-character ratio;
- exact-model-token flag (`false`).

No metric may be described as retrieval improvement before retrieval evaluation exists.

## Citation regression

For the Apple fixture:

- the corrected quote must be present in exactly one Child;
- that Child must map to
  `block_document_apple_2024_10k_p0022_b0027`;
- it must remain on PDF page 22 / pageIndex 21;
- its Parent must contain the Child ID;
- its contextual prefix and content Hash must be deterministic.

## Failure paths

Tests must cover:

- missing or invalid chunk config;
- unsupported document type;
- missing/corrupt/conflicting DocumentIR;
- unsafe Manifest filename;
- repeated boilerplate exclusion;
- headings and fallback section path;
- Parent max recursive splitting;
- Child max recursive splitting;
- overlap only on forced splits;
- page and Parent boundary enforcement;
- stable IDs and canonical bytes;
- conflicting existing ChunkSet bytes;
- API `NOT_STARTED`, `CHUNKED`, unknown document, and corrupt artifact states.

## Implementation sequence

1. Add this plan, ADR, and versioned chunk config.
2. Add shared ChunkConfig, tokenizer, Parent/Child, span, metrics, and ChunkSet models.
3. Add canonical serialization and local/MinIO ChunkSet storage.
4. Add deterministic boilerplate, heading, Parent, Child, overlap, and prefix builder.
5. Add Worker chunking service and explicit CLI.
6. Add compact Chunk API.
7. Add Context Units frontend audit card.
8. Add unit, API, frontend, and real Apple regressions.
9. Regenerate OpenAPI and TypeScript declarations.
10. Update Compose, README, status, and operational instructions.
11. Run full local, Docker, MinIO, browser, and CI verification.

## Non-goals

- Semantic Chunking, RAPTOR, Late Chunking, or LLM summaries
- model-specific tokenizer or exact embedding token counts
- table/graph-specific chunking before parser Artifacts exist
- embedding generation or vector storage
- Elasticsearch indexing, BM25, Dense, RRF, or reranking
- Retrieval Eval or claims of Recall/MRR/NDCG improvement
- PostgreSQL jobs, queues, SSE, or arbitrary path/network execution

## Definition of done

- Same DocumentIR and config produce identical canonical ChunkSet bytes.
- Every included source character is represented by at least one Child.
- Parent/Child links and IDs are deterministic and valid.
- Child chunks never cross page or Parent boundaries.
- Only forced long-span splits use overlap.
- Context prefix is deterministic, versioned, and included in Hash identity.
- Local and MinIO writes are immutable and idempotent.
- The real Apple quote regression resolves to one Child and one Parent.
- API and UI disclose chunk availability without claiming retrieval.
- All quality gates, Docker checks, browser checks, and CI pass.

## Verified outcome

The Apple 2024 Form 10-K regression produced:

```text
ChunkConfig fingerprint:
31e07fd44cc95818b6d90100b3a3a89e20cfbe42f0824de647aa649758a7d7e8

ChunkSet SHA-256:
bfc5b1219385a701b87dea23fe32328e3e2d4988d869eeba91d1f7268f73511c

Parents:              238
Children:             394
Maximum Child units:  698
Maximum prefixed:     751
Boilerplate excluded: 57 Blocks
Included coverage:    1.0
Exact model tokens:   false
```

The corrected buyback quote appears in exactly one Child on PDF page 22 /
pageIndex 21, includes Block `block_document_apple_2024_10k_p0022_b0027`,
and is linked to one Parent whose section path is:

```text
PART II
→ Item 5. Market for Registrant’s Common Equity, Related Stockholder Matters
  and Issuer Purchases of Equity Securities
→ Purchases of Equity Securities by the Issuer and Affiliated Purchasers
```
