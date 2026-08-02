# M5 Plan: Gated Embedding and Elasticsearch Index Foundation

- Status: Complete
- Date: 2026-08-02
- Branch: `feature/m5-embedding-index-foundation`
- Base branch: `feature/m4-parent-child-chunking`
- Related PRD sections: 14.2, 30, 35.7, 40, 43, 45, 48.1

## Objective

Consume only canonical M4 Child contexts and prove that AlphaLens can build,
verify, and publish a versioned Elasticsearch index without pretending that a
production embedding model or retrieval-quality result already exists:

```text
canonical ChunkSet
→ gated embedding candidate registry
→ deterministic fixture EmbeddingSet
→ immutable local/MinIO embedding cache
→ versioned Elasticsearch index with SmartCN and dense_vector
→ count, mapping, ID-set, plugin, and alias verification
→ atomic alias switch
→ compact API/UI audit state
```

M5 establishes reproducible contracts and operational failure boundaries. Hybrid
retrieval, RRF, reranking, Gold Dataset metrics, and model selection remain later
milestones.

## Architecture boundary

### Shared core

- Strict, versioned embedding-candidate registry.
- Strict deterministic fixture `EmbeddingConfig`.
- Frozen `EmbeddingRecord` and `EmbeddingSet` contracts.
- Canonical UTF-8 serialization and full-content fingerprints.
- Immutable local and MinIO `EmbeddingSetStore` adapters.
- Strict versioned `IndexConfig`.
- Frozen `IndexManifest`, index document, and inspection contracts.
- Elasticsearch adapter behind a provider-neutral protocol.

### Worker

- `python -m alphalens_worker.embedding --manifest <safe-name>`:
  - resolves the exact canonical ChunkSet;
  - embeds only `context_prefix + "\n" + content`;
  - writes an immutable EmbeddingSet;
  - returns `STORED` or `ALREADY_PRESENT`.
- `python -m alphalens_worker.indexing --manifest <safe-name>`:
  - resolves the exact ChunkSet and EmbeddingSet;
  - verifies Elasticsearch version and the SmartCN plugin;
  - creates a new identity-derived physical index;
  - bulk-indexes one document per Child;
  - validates mapping metadata, count, and the complete Child ID set;
  - atomically switches the configured alias only after all structural checks pass.

### API

- Exposes `GET /api/v1/documents/{document_id}/index`.
- Reports source, parse, chunk, embedding, Elasticsearch, and alias state
  separately.
- Re-verifies mapping metadata, document count, and expected Child IDs.
- Does not expose vectors, internal object keys, credentials, or unrestricted
  Elasticsearch access.

### Frontend

- Adds an `Index foundation` audit card to the Evidence Folio.
- Shows vector dimensions, analyzer, HNSW, indexed Child count, and alias state.
- Keeps these disclosures visible:
  - deterministic fixture vectors;
  - production model not selected;
  - semantic quality not evaluated;
  - product retrieval not performed;
  - retrieval quality not evaluated.

## Embedding model gate

The committed candidate registry contains:

- `BAAI/bge-m3`, 1,024 dimensions;
- `Qwen/Qwen3-Embedding-0.6B`, 1,024 dimensions.

Both remain:

```text
PENDING_HARD_NEGATIVE_EVAL
```

M5 does not download either model, pin a model revision, install Torch,
Transformers, or Sentence Transformers, or select a winner. The final choice
requires a versioned finance-domain Hard Negative dataset and measured retrieval
evaluation.

## Deterministic fixture embedding

M5 uses a clearly named infrastructure-test adapter:

```text
provider: deterministic_fixture
model: alphalens/deterministic-fixture-embedding
algorithm: SHA-256 counter stream
dimensions: 1024
normalization: L2
distance: cosine
input: contextualized_content
```

The algorithm is stable across runs and does not depend on Python's random-number
implementation. It exists only to exercise:

- content/config identity;
- vector dimensions and serialization;
- immutable caching;
- Elasticsearch dense-vector mapping;
- bulk indexing and integrity checks.

Every public contract must state:

```text
production_model = false
semantic_quality_evaluated = false
retrieval_performed = false
retrieval_quality_evaluated = false
```

These vectors must never be described as semantic embeddings or used to claim
Recall, MRR, NDCG, answer quality, or production readiness.

## Stable identity

Embedding config fingerprint:

```text
SHA-256(canonical full EmbeddingConfig JSON)
```

EmbeddingSet object key:

```text
documents/{document_id}/derived/embedding-set/
  {chunk_set_sha256}/{embedding_config_fingerprint}.json
```

EmbeddingSet identity:

```text
ChunkSet SHA-256
+ EmbeddingConfig fingerprint
+ ordered Child IDs
+ ordered contextualized-content Hashes
+ deterministic vectors
```

Index config fingerprint:

```text
SHA-256(canonical full IndexConfig JSON)
```

Index identity:

```text
SHA-256(
  ChunkSet SHA-256
  + EmbeddingSet SHA-256
  + EmbeddingConfig fingerprint
  + IndexConfig fingerprint
)
```

Physical index:

```text
alphalens_documents_v001_{first 12 index-identity hex characters}
```

Stable alias:

```text
alphalens_documents_current
```

## Elasticsearch mapping

One M4 Child becomes one Elasticsearch document whose `_id` equals `chunk_id`.

Required fields:

```text
chunk_id
parent_chunk_id
document_id
company_code
document_type
published_date
section_path
page_number
content
contextualized_content
content_hash
contextualized_content_hash
source_block_ids
chunk_set_hash
embedding_config_fingerprint
index_config_fingerprint
dense_vector
```

Mapping rules:

- `dynamic: strict`;
- identifiers and Hashes are `keyword`;
- `published_date` is `date`;
- `page_number` is `integer`;
- `content` and `contextualized_content` use the `smartcn` analyzer;
- `dense_vector` is 1,024-dimensional, cosine, indexed HNSW;
- mapping `_meta` records all AlphaLens artifact/config identities and disclosure
  flags.

PostgreSQL remains the future authority for business metadata. Elasticsearch stores
only retrieval fields and index metadata; M5 does not introduce an alternative
business source of truth.

## Publication protocol

```text
verify Elasticsearch major version
→ verify analysis-smartcn plugin
→ create new physical index
→ verify mapping and _meta
→ bulk index all Children
→ refresh
→ verify count
→ verify every expected Child ID via exact ID lookup
→ verify indexed ID-set Hash
→ atomically remove alias from old index(es) and add it to the new index
→ verify alias target
```

An existing physical index is never silently deleted or mutated. If its mapping,
identity, count, or IDs conflict with the expected build, the command fails closed.
An interrupted new index may remain orphaned for manual inspection, but it is never
published through the alias.

The exact-ID smoke check proves index plumbing, not relevance quality. PRD retrieval
and Eval publication gates will be revisited when production embeddings and a Gold
Dataset exist.

## Failure paths

Tests must cover:

- invalid candidate, embedding, or index config;
- missing/corrupt/conflicting ChunkSet;
- non-canonical or conflicting EmbeddingSet;
- wrong vector dimensions, non-finite values, or non-unit vectors;
- Child/Embedding order or Hash mismatch;
- unsupported Elasticsearch major version;
- missing SmartCN plugin;
- conflicting existing physical index;
- bulk item failure;
- count mismatch;
- missing/unexpected Child IDs;
- mapping `_meta` mismatch;
- alias pointing to the wrong index;
- API `NOT_STARTED`, `EMBEDDED`, `INDEXED`, unavailable engine, unknown document,
  and corrupt artifact states.

## Implementation sequence

1. Add this plan, ADR, and three committed configuration files.
2. Add embedding configuration, candidate registry, vector, EmbeddingSet, canonical
   serialization, and immutable storage.
3. Add index configuration, identity, manifest, mapping, index document, and backend
   protocol.
4. Add the deterministic fixture embedder and Worker embedding CLI.
5. Add the Elasticsearch adapter and Worker indexing CLI.
6. Add the SmartCN Elasticsearch image and Compose configuration.
7. Add the compact index API and frontend audit card.
8. Add unit, API, frontend, local artifact, MinIO, and real Elasticsearch tests.
9. Regenerate OpenAPI and TypeScript declarations.
10. Update README, status, and operational instructions.
11. Run full local, Docker, browser, and CI verification.

## Non-goals

- selecting or downloading BGE-M3 or Qwen3-Embedding
- Torch, Transformers, Sentence Transformers, CUDA, or GPU support
- semantic embedding-quality claims
- BM25 query APIs, Dense query APIs, Hybrid Retrieval, RRF, or reranking
- Gold Dataset, Recall, MRR, NDCG, answer Eval, or latency claims
- production answer generation or model calls
- PostgreSQL index/job history, Redis queues, or background retries
- GraphRAG, agents, Deep Research, or arbitrary network/tool execution

## Definition of done

- Same ChunkSet and fixture config produce identical canonical EmbeddingSet bytes.
- Every Child has exactly one 1,024-dimensional normalized vector.
- Local and MinIO writes are immutable and idempotent.
- Elasticsearch runs with the exact SmartCN plugin installed.
- A new identity-derived physical index is never updated in place.
- Mapping `_meta`, count, complete Child ID set, and alias target are verified.
- Alias publication is atomic and occurs only after structural checks pass.
- API and UI expose the audit chain without claiming semantic or retrieval quality.
- All repository quality gates, Compose checks, real-service checks, browser checks,
  and CI pass.

## Verified outcome

The Apple 2024 Form 10-K produced:

```text
Candidate selection:
PENDING_HARD_NEGATIVE_EVAL

EmbeddingConfig fingerprint:
902266753f4d3e354fe16631125ba01849ff0a9cd566cbe05ef4806c6d4ef2c1

EmbeddingSet SHA-256:
ab0d1ba6b24edb87d9f4cf258e3462c2a2aa0931dca4e7a34161cfac036b69db

EmbeddingSet bytes: 4,720,443
Vectors:              394
Dimensions:           1,024
Zero vectors:         0
Duplicate excess:    10 exact duplicate contextualized texts

IndexConfig fingerprint:
ece4d864403f95eb3a5561c0a70c9546d49b1a714be8f067a662bd6dc14ad5ae

Index identity:
0b2a170efbaa2bff7d79932e538018ae3f17728ad6b1fa0f07b39ef53527114b

Physical index:
alphalens_documents_v001_0b2a170efbaa

Alias:
alphalens_documents_current

Indexed Children: 394 / 394
Elasticsearch:    8.19.0
Plugin:           analysis-smartcn
Mapping:          strict + smartcn + cosine HNSW
```

Local and MinIO EmbeddingSet writes both returned `STORED`, then
`ALREADY_PRESENT`. Real Elasticsearch publication returned `CREATED` / `SWITCHED`,
then `ALREADY_PRESENT` / `ALREADY_CURRENT`. The API reported `INDEXED` with all
structural verification flags true.

Desktop and 390px browser checks passed with no horizontal document overflow and no
console warnings/errors. GitHub Actions run `30750171779` passed Frontend, Python,
Contract drift, and Docker Compose.
