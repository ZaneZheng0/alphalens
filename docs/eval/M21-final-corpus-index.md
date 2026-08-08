# M21 Final Corpus and Isolated Qwen Index

- Status: Completed local acceptance
- Verified on: 2026-08-08
- Frozen artifact date: 2026-08-05
- Corpus fingerprint:
  `7b3ebc970d1582dfde9483077094d4e2f77653c9f50c6e0ccd19b00f546c7aeb`
- Market fingerprint:
  `c0818dcde73db55c936cac15a542f3543b5534979bc1aef9e83972e01ae1a24a`
- Dataset fingerprint:
  `172c3e84c077ba39d778d05bcddd5a8c46c26eae2cb02685e5d7b3294c694f7f`
- Final holdback fingerprint:
  `4ad4b1a82262aa8a57cf51d3df8a02a7434945e2730a25c88d07d502fdf60e1a`
- Embedding Manifest fingerprint:
  `359e613a29521369b681e6691decd11b6f0c0b9126558ff7b9a94aa86d7a2999`
- Index Report fingerprint:
  `d243d35aad9cadcd375ff90bd7b982d22996f878e47454983b45ca5e93360825`

## Accepted boundary

M21 freezes one reproducible final data and retrieval foundation:

| Dimension | Accepted value |
|---|---:|
| Companies | 11 |
| Industries | 3 |
| Immutable documents | 123 |
| Event/correction chains | 31 |
| Parent units | 21,160 |
| Child units / vectors | 58,269 |
| Market calculations | 35 |
| Gold Cases | 200 |
| Smoke Cases | 20 |
| Sealed final Cases | 20 |

Company and event-chain ownership isolate development, held-out, final-test,
and adversarial splits. Final-test IDs do not enter Smoke, model selection,
ablation inputs, prompt tuning, or threshold selection.

## Embedding acceptance

All 123 document vector artifacts were loaded or created through the immutable
per-document cache. Each artifact is bound to:

- the final corpus and ChunkSet identity;
- ordered Child IDs;
- pinned Qwen3-Embedding-0.6B model and tokenizer revisions;
- dynamic QInt8 ONNX Runtime fingerprint;
- 1,024 dimensions and CPUExecutionProvider;
- complete token-window handling with no silent truncation;
- finite, L2-normalized float32 vectors.

The final Manifest records 58,269 vectors and retains
`production_approved=false` and `retrieval_quality_claimable=false`.

## Elasticsearch acceptance

| Item | Accepted value |
|---|---|
| Engine | Elasticsearch 8.19.0 |
| Required plugin | `analysis-smartcn` |
| Physical index | `alphalens_final_v003_22d969799a0d` |
| Index identity | `22d969799a0d290eed9ac89b6de33184a157c81293dbb8edbd89054447df31ba` |
| Alias | `alphalens_final_corpus_current` |
| Indexed Children | 58,269 |

The publication verified Mapping metadata, exact count, complete Child-ID set,
exact-ID smoke lookup, a single Alias target, and immutable index/report
identity. A second non-writing run returned `FINAL_INDEX_VERIFIED`,
`ALREADY_PRESENT`, and `ALREADY_CURRENT`.

## API and security acceptance

The M21 Validator verified:

- Guest access to protected final-foundation data is denied with
  `admin_session_required`;
- a local signed Admin session can read the corpus and evaluation foundation;
- API states are `FINAL_CORPUS_READY` and `FINAL_EVALUATION_DATA_READY`;
- the API reports the exact corpus/Dataset fingerprints, Alias, and 58,269
  indexed Children;
- all accepted M6-M20 frozen foundation endpoints retain their recorded states.

## Verification commands

~~~powershell
uv run python scripts/build_m21_final_index.py --write
uv run python scripts/build_m21_final_index.py
docker compose up -d --build migrate api worker web
uv run ruff check scripts/validate_m21_final_foundation.py
uv run pyright scripts/validate_m21_final_foundation.py
uv run python scripts/validate_m21_final_foundation.py
~~~

The final command returned `M21_FINAL_FOUNDATION_VALID`.

## Explicit non-claims

- M21 establishes corpus, vector, index, split, and API integrity; retrieval
  quality is not accepted until M22.
- SEC HTML viewer PDFs are deterministic projections, not official SEC PDFs.
- generated Dataset expansion is source-verified but not entirely manually
  labelled.
- the Answer LLM and real VLM remain disabled.
- the local Admin session is not enterprise IAM.
- `production_approved=false`; this is not a production SLA or investment
  system.
