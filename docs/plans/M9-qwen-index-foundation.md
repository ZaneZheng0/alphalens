# M9 Plan: Selected Qwen Corpus Index Foundation

- Status: Complete locally; Draft PR pending
- Date: 2026-08-03
- Branch: `feature/m9-qwen-index-foundation`
- Base branch: `feature/m8-embedding-model-selection`
- Related PRD sections: 11.3, 17.2, 30, 40, 43, 46.2, 47

## Objective

Consume the immutable M8 selection result without modifying the formal experiment:

```text
frozen M7 corpus and ChunkSets
→ verified M8 Qwen selection and runtime identity
→ committed Qwen foundation EmbeddingConfig
→ immutable per-document Qwen vector artifacts
→ one corpus-wide Elasticsearch physical index
→ complete structural verification
→ atomic foundation alias publication
```

M9 creates the real dense-vector index foundation for later retrieval. It does not
add a product query endpoint, Hybrid Retrieval, RRF, reranking, answer generation,
or a production-quality claim.

## Frozen inputs

M9 must fail closed unless all of the following remain unchanged:

- M7 temporal corpus and batch report;
- M7 temporal Gold Dataset;
- M8 experiment config and formal report;
- M8 selected candidate `qwen3-embedding-0.6b`;
- Qwen model/tokenizer revision;
- Qwen runtime fingerprint and quantized ONNX file identities;
- all ten canonical v2 ChunkSets and ordered Child IDs.

The formal M8 report remains read-only. M9 configuration and reports are separate
artifacts.

## Foundation EmbeddingConfig

Add one committed configuration that records:

- candidate, model, model revision, tokenizer revision;
- dimensions, normalization, pooling, input field, and query instruction;
- ONNX Runtime provider, QInt8 profile, runtime fingerprint;
- owning M8 config/report identities;
- `selected_for_indexing=true`;
- `production_approved=false`;
- `retrieval_quality_claimable=false`.

The configuration fingerprint participates in every downstream identity.

## Vector artifact boundary

M8 already produced one immutable, Hash-verified `float32` NumPy vector artifact per
document. M9 promotes only the selected Qwen artifacts into the index foundation:

- each cache Manifest is revalidated against the exact runtime, ChunkSet, and ordered
  Child IDs;
- each vector file Hash, byte size, dtype, shape, finite value, and L2 norm is
  revalidated;
- a canonical corpus embedding Manifest records every document-level artifact and
  the complete vector identity;
- absent or partial artifacts may be rebuilt only through the same pinned Qwen
  runtime and are never synthesized.

The large runtime and vector files remain ignored local artifacts. Git stores only
configuration, compact identities, tests, and reports.

## Corpus index

Publish one immutable physical index containing all 2,610 M7 Children:

```text
alias: alphalens_filings_foundation_current
mapping: SmartCN text + 1,024-d cosine HNSW
source: exact selected Qwen vector artifacts
```

The index identity binds:

- corpus fingerprint;
- complete ordered document and ChunkSet identities;
- corpus embedding Manifest fingerprint;
- foundation EmbeddingConfig fingerprint;
- index configuration fingerprint;
- complete Child ID set Hash.

The existing M5 fixture index and alias remain untouched.

## Publication gates

Before switching the alias, verify:

- Elasticsearch major version and SmartCN plugin;
- exact mapping `_meta`;
- exactly 2,610 indexed Children;
- complete Child ID set;
- one exact-ID smoke read;
- every indexed record carries the expected upstream fingerprints;
- the physical index is immutable and identity-derived.

After publication, verify the alias has exactly one target.

## API and frontend

Add a compact foundation-index audit projection that exposes:

- selected Qwen identity;
- corpus/document/Child counts;
- physical index and alias;
- Mapping, count, complete-ID, exact-ID, and alias checks;
- `product_retrieval_available=false`;
- `production_approved=false`;
- explicit note that M10 must add and evaluate the query path.

The UI must replace the historical “selected model is not indexed” statement only
after the live foundation index is verified. It must not imply that Hybrid
Retrieval or a product answer path exists.

## Failure paths

Tests must cover:

- missing/corrupt M8 report;
- selected-candidate drift;
- runtime fingerprint drift;
- vector artifact Hash/shape/order drift;
- corpus or ChunkSet drift;
- duplicate or cross-company Child IDs;
- physical-index mapping/count/ID conflicts;
- alias publication failure;
- API missing/corrupt report and unavailable Elasticsearch;
- frontend loading, error, unavailable, and verified states.

Default tests use synthetic vectors and a fake search backend. Live Qwen runtime and
Elasticsearch work remain explicit integration steps.

## Definition of done

- separate Qwen foundation configuration is committed and validated;
- all ten selected Qwen vector artifacts are revalidated;
- a canonical corpus embedding identity is produced;
- one corpus-wide Elasticsearch index is built from Qwen vectors;
- all structural gates pass before and after alias publication;
- API and UI expose the verified foundation without enabling product retrieval;
- local frontend/Python/contract/Compose checks pass;
- live Compose index publication and browser audit pass;
- `docs/STATUS.md`, ADR, Eval/Index report, and README are updated honestly.
