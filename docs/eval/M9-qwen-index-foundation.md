# M9 Selected Qwen Corpus Index Foundation

- Date: 2026-08-03
- Status: `FOUNDATION_INDEX_PUBLISHED`
- Candidate: `qwen3-embedding-0.6b`
- Product retrieval: unavailable
- Production approved: false

## Frozen ownership

```text
M8 Config:
bf96c431ddfd15b9feb0f5ed78b63595db66c4f28cf5248ae205b688123986bc

M8 Report:
42a1b87ea10be603511215d5babfc18a61effcdb2239a37ffb011af70e724fe6

M8 Run:
3b817b3ed195c135b1ed54ee6f48499518dcafe5e14abdc148b4bcb35a853f23

Qwen Runtime:
cc00e3edc93849cde26ca89cab39dea0166b1ef1a18eafdb28cb79d4ad501d67

M7 Corpus:
2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4
```

M9 did not modify the held-out Dataset, candidate metrics, gate, tie breakers,
Prompt, revisions, or Runtime profile.

## Materialized identities

```text
EmbeddingConfig:
qwen3-embedding-0.6b-foundation-v1
c3e8bdaf00939e6aa68532374c4012948abe2c51aff12bb61ed102558dc9c37d

Corpus Embedding Manifest:
qwen_embedding_corpus_foundation_v1
82c1edabf78dd508bc977ee7629423214e4c51112e7acc626b89ffeb5478393b

IndexConfig:
elasticsearch-filings-foundation-v1
1beea3d8936231a709d62274a7d6bb48a65bfd45c7e47d33bb38352e8a9c271b

Index Report:
qwen_corpus_index_foundation_v1
03fc8ac3955d4ccf6f3cd7d19728c3379a7a5970e2f4055e21db20a88a608cc4

Index identity:
ca866c030b4ea595b1e09537f6d3ad47d8f76183123ee6ddf0d03be81d738a37
```

## Published index

| Field | Value |
|---|---|
| Physical index | `alphalens_filings_v002_ca866c030b4e` |
| Alias | `alphalens_filings_foundation_current` |
| Elasticsearch | `8.19.0` |
| Analyzer | `smartcn` |
| Vector | 1,024-d cosine HNSW |
| Source documents | 10 |
| Companies | 2 |
| Indexed Children | 2,610 |
| Complete Child ID set Hash | `1f02df70…78f5` |

## Publication verification

- Qwen Runtime files and fingerprint verified;
- all ten vector Cache Manifests verified;
- vector file Hash, size, float32 shape, finite values, and L2 normalization
  verified;
- all vector artifacts bound to exact ChunkSet Hash and ordered Child IDs;
- Elasticsearch major version and SmartCN plugin verified;
- Mapping `_meta` matched the complete expected identity;
- indexed count was exactly 2,610;
- complete Child ID and exact-ID checks passed;
- Alias had exactly one target;
- immediate rerun returned `ALREADY_PRESENT` and `ALREADY_CURRENT`.

## API and frontend

```text
GET /api/v1/indexes/foundation
```

The endpoint cross-validates M7, M8, and M9 compact artifacts and verifies the
live Elasticsearch Mapping, count, plugin, and Alias target. The frontend Index
Docket displays the selected Runtime, corpus, HNSW index chain, checks, and
capability boundary.

## Boundary

This is an indexing result, not a retrieval-quality result. Product BM25, Dense,
Hybrid Retrieval, RRF, reranking, query latency, answer generation, Temporal RAG,
and production approval remain unavailable.
