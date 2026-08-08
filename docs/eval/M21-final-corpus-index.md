# M21 Final Corpus and Isolated Qwen Index

- Status: Completed local acceptance; Evidence-label remediation accepted
- Verified on: 2026-08-08
- Frozen artifact date: 2026-08-05
- Corpus fingerprint:
  `e435e075862434961b18221f52dd873faf1e9158e839cd561e293d3d0178ea5f`
- Market fingerprint:
  `e426602df2644ab31f975ab991cfe1e333d0f6d171b8176ef4e4c25ae0692f5e`
- Dataset fingerprint:
  `61c392d7b16d585ae9c162967cc20abcccc127bde312f1747c682933d5133a16`
- Final holdback fingerprint:
  `6d4f1cd7c1f637397cc3ea45952cd7208d5f7c4aaabd0f44389227210eeed71c`
- Embedding Manifest fingerprint:
  `41ae48221a9177d6510be25aee7b4b151c493bf93ea3d31e00bcfe413416e0de`
- Index Report fingerprint:
  `c7dbb25c0eccdd057580880f8c600937e94e46411c1df672aa2a7ac1b1039f25`

## Pre-final Evidence-label remediation

The first M22 Acceptance run was rejected because it exposed a Gold-label
defect: many automatically selected repurchase anchors were table-of-contents
entries or isolated headings. The final holdback had not been executed.

On 2026-08-08, `scripts/repair_m21_final_evidence.py` recomputed anchors only
from the frozen DocumentIR and ChunkSet artifacts:

- 113 of 120 repurchase anchors changed;
- every replacement is an exact source Block quote fully covered by a Child;
- executed amount/share disclosures are preferred over authorization facts,
  which are preferred over generic descriptions;
- headings, cross-references, mortgage/loan repurchases, and repo-accounting
  homonyms fail the selection gate;
- source bytes, viewer PDFs, DocumentIR, ChunkSets, vectors, model identity, and
  indexed Child content did not change;
- Corpus-bound Market, Dataset, Holdback, Embedding Manifest, Index Report, and
  physical-index identities were explicitly re-frozen.

The rejected Acceptance report is diagnostic evidence only. It is not a quality
result and the sealed final-test Cases remain unseen. See ADR-0025.

## Pre-final question and query-plan alignment

A post-repair Smoke diagnostic showed a second evaluation defect: several
questions were broader than their required Block-level Evidence, and temporal
Cases required intermediate Blocks even though their expected claims compared
only the first and last event-chain disclosures. The runner also used one broad
company/As-Of query despite having exact filing or event-chain metadata.

Before any final-test execution, the Dataset and retrieval policy were
re-frozen so that:

- questions explicitly target the labelled repurchase, correction, market, or
  visual fact;
- temporal required Evidence contains the first and last endpoints only;
- non-temporal queries fail closed unless company plus filing As-Of resolves one
  exact document;
- temporal Cases execute two endpoint-filtered queries and merge each lane with
  balanced RRF;
- Chinese questions receive a fixed versioned English repurchase/correction/visual expansion;
- query construction never reads a Gold quote, answer, Block ID, or Child ID.

The retrieval Config fingerprint is
`59ca30ccf61416a839caf2f846b37e096a3f1ee712208434a1824db438c53991`.
Corpus, vectors, index content, physical index, and Alias did not change. The
M21 live validator passed again and the final holdback remains unexecuted. See
ADR-0026.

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
| Physical index | `alphalens_final_v003_e8e8fb37302f` |
| Index identity | `e8e8fb37302f9e97da609470fa936f57c3af7ebe64a4d0365424c7f4c9855bab` |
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
uv run python scripts/repair_m21_final_evidence.py
uv run python scripts/build_m21_final_dataset.py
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
