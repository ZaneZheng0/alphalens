# AlphaLens Implementation Status

> Last updated: 2026-08-10
> Current milestone: M25 Security and Quality Hardening — completed
> Product source of truth: `docs/product/AlphaLens-PRD.md`

## Status legend

- ✅ Completed and verified
- 🚧 In progress
- ⬜ Not started
- 🧪 Scaffolded but not a completed product capability

## M25 Security and Quality Hardening

| Capability | Status | Evidence |
|---|---|---|
| PDF.js security baseline | ✅ | `pdfjs-dist 6.2.108`; API/Worker version aligned; two real PDF canvases and two server-owned BBox highlights rendered in browser |
| Local runtime exposure | ✅ | Compose host ports bind to loopback by default; static web security headers are versioned |
| CI runtime baseline | ✅ | current official Action majors, bounded concurrency, and per-job timeouts |
| Public repository hygiene | ✅ | neutral engineering case study, security/contribution guidance, issue templates, Dependabot, and generated-file attributes |
| Frontend delivery quality | ✅ | six lazy routes, bilingual visible shell, localized correction defaults, mobile target-size and status refinements |
| API runtime hardening | ✅ | dependency-aware readiness returns `503 not_ready`; stale request-guard buckets are reclaimed |
| Browser acceptance | ✅ | six default route states at desktop and 390 px; no page overflow, no unintended English-shell Han copy, no console error/warning |

M25 verification on 2026-08-10:

- `pdfjs-dist` is pinned through the workspace to `6.2.108`; production audit
  reported no known vulnerabilities;
- a restarted Vite development server loaded the matching `6.2.108` API and
  module Worker, then rendered two TransUnion PDF canvases and two normalized
  server-owned Evidence highlights without console errors;
- route splitting reduced the entry chunk from the previous monolithic
  approximately `1,188 kB` observation to `336.69 kB` (`106.60 kB` gzip);
  the Research route is `222.99 kB` (`63.47 kB` gzip), while the other five
  route chunks range from `10.67 kB` to `48.60 kB`;
- all six default route states passed desktop and `390 × 844` browser checks;
  the English shell retained Han text only in the intentional `中文` language
  control, and no document-level horizontal overflow was observed;
- readiness success and dependency-failure paths, plus request-guard stale-key
  reclamation, are covered by automated tests;
- repository governance now includes `SECURITY.md`, `CONTRIBUTING.md`, issue
  templates, Dependabot, current Action runtimes, and neutral public delivery
  wording;
- accepted evidence is recorded in
  `docs/eval/M25-security-quality-hardening.md` and ADR-0030;
- M25 did not rerun or mutate the sealed M22 Final Holdback or accepted M23
  reports.

## M0 Bootstrap

| Capability | Status | Evidence |
|---|---|---|
| Git repository | ✅ | Local `main` tracking private `origin/main` |
| Repository guidance | ✅ | Root `AGENTS.md` |
| pnpm workspace | ✅ | `pnpm-workspace.yaml` |
| uv workspace | ✅ | Root and member `pyproject.toml` files |
| React/Vite web | 🧪 | Bootstrap page and health-query test |
| FastAPI API | 🧪 | Liveness/readiness endpoints |
| Python worker | 🧪 | Idle heartbeat process |
| TypeScript API client | 🧪 | OpenAPI generation pipeline |
| Docker Compose | 🧪 | Web/API/Worker/PostgreSQL/Elasticsearch/MinIO |
| Frontend quality gates | ✅ | ESLint, TypeScript, Vitest, Vite build |
| Python quality gates | ✅ | Ruff, Pyright, Pytest |
| GitHub Actions | ✅ | Run `30607159790` passed Frontend, Python, Contract drift, and Docker Compose jobs |
| ADR process | ✅ | Template and ADR-0001 |

## M1 Deterministic Fixture Vertical Slice

| Capability | Status | Evidence |
|---|---|---|
| Public filing fixture | ✅ | Apple Inc. 2024 Form 10-K provenance manifest |
| Research Task API | ✅ | Create task and fetch completed snapshot |
| Structured ResearchAnswer | 🧪 | Deterministic server-owned summary and Claim |
| Claim-Level Citation metadata | 🧪 | Server-owned evidence, document, page, and quote mapping |
| Generated frontend contract | ✅ | Pydantic → OpenAPI → TypeScript |
| Research Workbench | 🧪 | Query, Trace, Answer, Claim, and Evidence panels |
| Citation interaction | 🧪 | Zustand selection plus Citation detail request |
| Capability disclosure | ✅ | Response states no retrieval and no model call |
| Failure paths | ✅ | Unsupported query/filter and unknown identifier handling |
| GitHub Actions | ✅ | Pull Request run `30617665673` passed all four jobs |

## M2 Reproducible Document Foundation

| Capability | Status | Evidence |
|---|---|---|
| Versioned document identity | ✅ | Strict Manifest includes source URL, host, byte size, SHA-256, MIME, and filename |
| Controlled public-source acquisition | 🧪 | Worker CLI accepts a safe Manifest filename and one allowlisted Apple filing |
| Source security boundary | ✅ | HTTPS, exact host, public IP, no redirects, timeout, size, MIME, PDF magic, and Hash checks |
| Idempotent immutable snapshot | ✅ | First local/MinIO run `STORED`; repeat run `ALREADY_PRESENT` without another download |
| Object-store abstraction | ✅ | Local filesystem and MinIO adapters behind `DocumentObjectStore` |
| Document metadata API | ✅ | `GET /api/v1/documents/{document_id}` |
| Document content API | ✅ | Full PDF and one RFC-style byte range with immutable headers |
| Explicit content failure state | ✅ | Known metadata without an object returns `document_content_unavailable` |
| Manifest-backed Citation projection | ✅ | M1 document metadata, page locator, Hash, and content URL come from the catalog |
| Evidence Folio provenance UI | 🧪 | Snapshot status, compact SHA-256, local snapshot, and official-source actions |
| MinIO integration | ✅ | Real source stored, inspected, and range-streamed through MinIO |
| Full Compose startup | ✅ | Web, API, Worker, PostgreSQL, Elasticsearch, and MinIO reached healthy/running state |
| GitHub Actions | ✅ | Draft PR run `30622799251` passed all four jobs |

## M3 Deterministic PDF Preflight and DocumentIR

| Capability | Status | Evidence |
|---|---|---|
| Exact parser identity | ✅ | PyMuPDF `1.28.0`, committed `pymupdf-v1`, runtime mismatch fails closed |
| Parser-independent DocumentIR | ✅ | Frozen Document/Page/Block/Artifact contracts in `alphalens-core` |
| Deterministic coordinates | ✅ | Rendered-orientation normalized top-left BBox with committed 6-decimal precision |
| Canonical derived artifact | ✅ | Stable UTF-8 JSON, sorted keys, no wall-clock timestamp, byte-level SHA-256 |
| Derived cache identity | ✅ | Source SHA-256 + parser fingerprint object key |
| Idempotent derived storage | ✅ | Local and MinIO `STORED`, then `ALREADY_PRESENT` with identical IR Hash |
| Structural quality state | ✅ | `PARSED` / `PARTIALLY_PARSED`; explicit `FAILED` / `QUARANTINED` CLI failures |
| Parse metadata API | ✅ | `GET /api/v1/documents/{document_id}/parse` |
| Citation locator correction | ✅ | Real PDF verifies page 22, pageIndex 21, printed page 19, Block 27, and two quote Rects |
| Evidence Folio parse UI | 🧪 | Parser/config, page/Block counts, quality disclosure, and coordinate contract |
| Parser failure persistence | ⬜ | PostgreSQL job/failure history remains a later milestone |
| GitHub Actions | ✅ | Draft PR run `30628816733` passed all four jobs |

## M4 Deterministic Parent-Child Context Units

| Capability | Status | Evidence |
|---|---|---|
| Versioned ChunkConfig | ✅ | `parent-child-v1`; full canonical config fingerprint |
| Boundary budget | ✅ | Dependency-free `unicode-budget` `1.0`; exact model tokens explicitly false |
| Boilerplate filtering | ✅ | Top/bottom coordinate bands plus three-page normalized repetition threshold |
| Structure fallback | ✅ | Parser Section Path first; deterministic PART/Item/generic heading fallback |
| Parent contexts | ✅ | Section-aware, multi-page capable, maximum 2,500 budget units |
| Child contexts | ✅ | Page-local, Parent-local, maximum 700 budget units |
| Recursive fallback | ✅ | Deterministic paragraph/line/sentence/clause/whitespace boundary hierarchy |
| Overlap boundary | ✅ | Only forced long Source Span splits may overlap; synthetic regression verifies it |
| Source traceability | ✅ | Ordered Block IDs, character offsets, page identity, and normalized BBoxes |
| Contextual Prefix | ✅ | Manifest-owned deterministic metadata, independent `v1`, included in content Hash |
| Canonical ChunkSet | ✅ | Stable UTF-8 JSON, deterministic IDs, no wall-clock timestamp |
| Derived cache identity | ✅ | DocumentIR SHA-256 + full ChunkConfig fingerprint |
| Idempotent storage | ✅ | Local and MinIO `STORED`, then `ALREADY_PRESENT` |
| Chunk metadata API | ✅ | `GET /api/v1/documents/{document_id}/chunks` |
| Evidence Folio chunk UI | 🧪 | Parent/Child counts, Child max, tokenizer, prefix version, and disclosure card |
| Real Apple regression | ✅ | 238 Parents, 394 Children, 57 boilerplate Blocks excluded, included coverage 1.0 |
| Citation regression | ✅ | Buyback quote appears in exactly one Child on PDF 22 / pageIndex 21 / Block 27 |
| GitHub Actions | ✅ | Draft PR run `30636255199` passed all four jobs |

## M5 Gated Embedding and Elasticsearch Index Foundation

| Capability | Status | Evidence |
|---|---|---|
| Production candidate gate | ✅ | BGE-M3 and Qwen3-Embedding-0.6B remain `PENDING_HARD_NEGATIVE_EVAL` |
| Deterministic Fixture Embedder | ✅ | Versioned SHA-256 counter stream; 1,024 dimensions; L2 normalized |
| Honest model disclosure | ✅ | `production_model=false`; semantic/retrieval quality flags remain false |
| Canonical EmbeddingSet | ✅ | Stable UTF-8 JSON and full EmbeddingConfig fingerprint |
| Embedding cache identity | ✅ | ChunkSet SHA-256 + EmbeddingConfig fingerprint |
| Local and MinIO EmbeddingSet | ✅ | `STORED`, then `ALREADY_PRESENT` with the same Hash |
| Elasticsearch client | ✅ | Official Python client `8.19.0` behind an Adapter |
| SmartCN runtime | ✅ | Custom Elasticsearch `8.19.0` image with `analysis-smartcn` |
| Strict retrieval mapping | ✅ | SmartCN text fields plus 1,024-d cosine HNSW `dense_vector` |
| Immutable physical index | ✅ | Identity-derived `alphalens_documents_v001_0b2a170efbaa` |
| Publication integrity | ✅ | Mapping `_meta`, count, full Child IDs, exact-ID smoke, and plugin checks |
| Atomic alias | ✅ | `alphalens_documents_current` points only to the verified physical index |
| Compact index API | ✅ | `GET /api/v1/documents/{document_id}/index` |
| Index publication UI | 🧪 | Candidate gate, vector shape, SmartCN/HNSW, indexed count, and Alias chain |
| Product retrieval | ⬜ | No BM25/Dense/Hybrid query path, RRF, reranking, or retrieval quality claim |
| GitHub Actions | ✅ | Draft PR run `30750171779` passed all four jobs |

## M6 Finance Gold Dataset and Retrieval Eval Foundation

| Capability | Status | Evidence |
|---|---|---|
| Stable Gold labels | ✅ | `document_id` + Block ID + page + exact character range; never Chunk ID |
| Finance foundation Dataset | ✅ | 20 manually audited Apple 2024 Form 10-K development cases |
| Hard Negative annotations | ✅ | 20 confusable spans with typed reason and human rationale |
| Language slices | ✅ | 16 English and 4 Chinese questions |
| Leakage controls | ✅ | Leakage and near-duplicate groups cannot cross splits |
| Honest split boundary | ✅ | `development_only_single_document_fixture`; selection eligibility false |
| Exact artifact validation | ✅ | Every label verified against canonical DocumentIR/current Child coverage; Hard Negatives are Child-separated from referenced Evidence |
| Retrieval metrics | ✅ | Deterministic Evidence Recall@5/10, MRR, NDCG@10 |
| Failure analysis | ✅ | Per-case failure codes plus language, query-type, and tag slices |
| Lexical smoke Adapter | ✅ | Dependency-free deterministic BM25 over canonical contextualized Children |
| Canonical Eval report | ✅ | Dataset, corpus, config, ranked outputs, metrics, slices, and run identity |
| Candidate Dataset gate | ✅ | Dataset available but `FOUNDATION_DEVELOPMENT_ONLY`; models not evaluated |
| Eval audit API | ✅ | `GET /api/v1/evaluations/retrieval/foundation` |
| Eval audit frontend | 🧪 | Dataset, metrics, bilingual calibration, and capability disclosure card |
| Production candidate Eval | ↗ M8 | M6 did not run candidates; M8 later completed a separate company-held-out foundation selection |
| GitHub Actions | ✅ | Draft PR run `30758972025` passed Frontend, Python, Contract drift, and Docker Compose |

## M7 Multi-Document Temporal Corpus Foundation

| Capability | Status | Evidence |
|---|---|---|
| Frozen public corpus | ✅ | 10 verified official PDFs: 6 Apple development and 4 NVIDIA held-out filings |
| Canonical corpus identity | ✅ | `temporal_repurchase_foundation_v1`; fingerprint `2c1fb60e…72f4` |
| Filing ChunkConfig v2 | ✅ | `parent-child-filings-v2` supports 10-K/10-Q without mutating historical v1 |
| Bounded corpus Worker | ✅ | Safe corpus filename; deterministic acquire → parse → chunk order |
| Batch failure boundary | ✅ | Explicit document/stage attribution and deterministic canonical report |
| Idempotent corpus rebuild | ✅ | 10 source, 10 DocumentIR, and 10 ChunkSet stages all returned `ALREADY_PRESENT` |
| Temporal domain contracts | ✅ | Strict CorpusDocument, CorporateEvent, DocumentRelation, Corpus, and Batch models |
| Temporal relation evidence | ✅ | 8 chronological `PROGRESSES` edges verified against source DocumentIR Blocks |
| Honest relation semantics | ✅ | No fabricated `CORRECTS`, `SUPERSEDES`, or `CANCELS` |
| Split isolation | ✅ | Company, event-chain, and related-document leakage fails closed |
| Multi-document Dataset | ✅ | 10 source documents; 16 cases; 21 Evidence; 16 Hard Negatives |
| Held-out boundary | ✅ | 8 Apple development and 8 NVIDIA held-out cases; held-out tuning prohibited |
| Artifact label validation | ✅ | Exact Block text/page/range, v2 Child coverage, and independently rankable negatives |
| Temporal corpus API | ✅ | `GET /api/v1/corpora/temporal/foundation` returns cross-verified audit state |
| Temporal timeline frontend | 🧪 | AAPL/NVDA switch, filing nodes, Evidence markers, and relation counts |
| Capability disclosure | ✅ | `MODEL_SELECTION_NOT_RUN`; `ADVERSARIAL_SPLIT_DEFERRED`; no retrieval or Temporal RAG |
| Production model selection | ↗ M8 | M7 froze the pre-selection boundary; M8 later selected only an indexing foundation candidate |
| GitHub Actions | ✅ | Draft PR run `30792942009` passed Frontend, Python, Contract drift, and Docker Compose |

## M8 Pinned Embedding Candidate Selection

| Capability | Status | Evidence |
|---|---|---|
| Frozen experiment config | ✅ | Canonical config fingerprint `bf96c431…86bc`; unchanged M7 corpus and Dataset |
| Candidate revisions | ✅ | Exact BGE-M3 `5617a9f…` and Qwen3-Embedding-0.6B `97b0c61…` model/tokenizer commits |
| Deployment profile | ✅ | ONNX Runtime `1.28.0`; CPUExecutionProvider; dynamic QInt8; AVX2; batch 4 |
| Runtime dependency gate | ✅ | Exact versions checked at runtime; model-export dependencies remain an explicit Extra |
| Quantized graph verification | ✅ | BGE 96/144 and Qwen 112/196 DynamicQuantizeLinear/MatMulInteger nodes |
| Runtime fingerprints | ✅ | BGE `600c1087…f336`; Qwen `cc00e3ed…d67` |
| Direct ONNX Adapters | ✅ | BGE `sentence_embedding`; Qwen `position_ids` + last-token pooling; L2 normalization |
| Exact token preflight | ✅ | 2,610 Children and 16 queries; BGE max 727/41, Qwen max 958/67; zero truncation |
| Resumable vector cache | ✅ | Immutable per-document `.npy`; runtime/config/ChunkSet/ordered Child IDs strongly bound |
| Safe M8 CLI | ✅ | Filename-owned config; idempotent `prepare`; clean-freeze-gated `run` |
| Selection policy | ✅ | Gate and tie breakers committed before formal metrics |
| Freeze-ready quality gates | ✅ | Frontend 4 tests/build; Python 137 tests; Ruff/Pyright; M7 validator; Compose; API/Worker image |
| Formal lexical reference | ✅ | Recall@10 `0.718750`; MRR `0.396875`; NDCG@10 `0.459543`; reference only |
| BGE held-out gate | ✅ | Failed: Recall@10 `0.625`; 3 zero-hit cases |
| Qwen held-out gate | ✅ | Passed: Recall@10 `0.875`; MRR `0.625`; NDCG@10 `0.677109`; 1 zero-hit |
| Foundation decision | ✅ | `qwen3-embedding-0.6b`; `FOUNDATION_SELECTED_FOR_INDEXING` |
| Selection API | ✅ | `GET /api/v1/evaluations/embedding-selection/foundation` cross-validates Config, Report, Lexical Reference, Dataset, Corpus, per-Case metrics, company filters, gates, and decision |
| Candidate comparison frontend | ✅ | BGE/Qwen held-out metrics, 75% gate rail, failure reasons, runtime observation, lexical reference, selected foundation, loading/error/empty states, and capability disclosures |
| Production approval | ⬜ | `production_approved=false`; `retrieval_quality_claimable=false` |

## M9 Selected Qwen Corpus Index Foundation

| Capability | Status | Evidence |
|---|---|---|
| Immutable M8 ownership | ✅ | M8 Config, Report, Run ID, metrics, gate, and freeze result remain unchanged |
| Foundation EmbeddingConfig | ✅ | `qwen3-embedding-0.6b-foundation-v1`; fingerprint `c3e8bdaf…c37d` |
| Selected runtime verification | ✅ | Exact Qwen Runtime fingerprint `cc00e3ed…d67` and ONNX/tokenizer file identities |
| Ten vector artifacts | ✅ | Runtime, ChunkSet, ordered Child IDs, file Hash/size, float32 shape, finite values, and L2 normalization revalidated |
| Corpus embedding Manifest | ✅ | `qwen_embedding_corpus_foundation_v1`; fingerprint `82c1edab…393b` |
| Separate IndexConfig | ✅ | `elasticsearch-filings-foundation-v1`; does not modify the M5 Fixture Alias |
| Corpus-wide physical index | ✅ | `alphalens_filings_v002_ca866c030b4e`; 10 filings and 2,610 Children |
| Publication integrity | ✅ | SmartCN plugin, Mapping `_meta`, exact count, complete Child IDs, exact-ID smoke, and Alias target |
| Atomic foundation Alias | ✅ | `alphalens_filings_foundation_current` points only to the verified M9 physical index |
| Idempotent publication | ✅ | Immediate rerun returned `ALREADY_PRESENT` and `ALREADY_CURRENT` |
| Foundation index API | ✅ | `GET /api/v1/indexes/foundation` cross-validates M7/M8/M9 artifacts and live Elasticsearch state |
| Index Docket frontend | ✅ | Qwen Runtime, Corpus, HNSW chain, checks, Alias, loading/error states, and capability boundary |
| Product retrieval | ⬜ | No BM25/Dense query endpoint, Hybrid Retrieval, RRF, reranker, or answer path |
| Production approval | ⬜ | `production_approved=false`; `retrieval_quality_claimable=false` |

## M10 Hybrid Retrieval Foundation

| Capability | Status | Evidence |
|---|---|---|
| Frozen QueryBundle | ✅ | Raw/normalized query, language, query type, hard Metadata Filter, route, and Config fingerprint for all 16 Cases |
| Real BM25 lane | ✅ | Elasticsearch SmartCN over `contextualized_content^2` + `content`; Top 30 |
| Real Dense lane | ✅ | Selected Qwen dynamic-QInt8 query vectors against M9 HNSW; Top 30 / candidates 100 |
| Metadata Filter parity | ✅ | BM25 and Dense use the same company/document/type/date filter contract |
| Application-layer RRF | ✅ | Equal weights, `k=60`, deterministic Child-ID tie break, and per-source contribution trace |
| Stable-Evidence evaluation | ✅ | Every BM25/Dense/RRF Case recomputed against frozen Block-span labels and Hard Negatives |
| Held-out BM25 | ✅ | Recall@10 `0.750000`; MRR `0.458333`; NDCG@10 `0.470754`; 2 Zero-Hit |
| Held-out Dense | ✅ | Recall@10 `0.875000`; MRR `0.437829`; NDCG@10 `0.548260`; 0 Zero-Hit |
| Held-out RRF | ✅ | Recall@10 `0.875000`; MRR `0.703125`; NDCG@10 `0.695469`; HN outrank `0.250000` |
| Pre-registered gate | ✅ | RRF passed Recall, Zero-Hit, Hard Negative, Chinese, and non-regression requirements |
| Canonical report | ✅ | Run `17865974…82e2`; report fingerprint `19dfa486…759f` |
| Report validator | ✅ | `scripts/validate_m10_hybrid_retrieval.py` checks M7/M9 identities, per-Case metrics, RRF, and experiment commit |
| Live Alias validation | ✅ | API verifies Elasticsearch runtime/plugin, Mapping `_meta`, 2,610 count, physical index, and single Alias target |
| Retrieval summary API | ✅ | `GET /api/v1/evaluations/retrieval/hybrid/foundation` |
| Frozen Case Debug API | ✅ | `GET /api/v1/retrieval/debug/cases/{case_id}` exposes three lanes and RRF provenance |
| Retrieval Observatory | ✅ | Strategy metrics, protocol, selectable Cases, ranked lanes, timing, loading/error/empty states, and boundaries |
| Live arbitrary query | ⬜ | M10 replays a frozen real-index run; it does not load Qwen in the API or execute user-defined queries |
| Reranker | ⬜ | Explicitly deferred to M11 |
| Product answer path | ⬜ | Fixed M1 ResearchAnswer remains independent of M10 retrieval |
| Production approval | ⬜ | `production_approved=false`; `retrieval_quality_claimable=false` |

## M11 Cross-Encoder Reranker Foundation

| Capability | Status | Evidence |
|---|---|---|
| Pre-registered Config | ✅ | `reranker-selection-onnx-int8-v1`; corrected pre-score fingerprint `02aee291…bbd7` |
| Frozen candidate pool | ✅ | Exactly the committed M10 RRF Top 30 for every one of 16 Cases |
| BGE candidate | ✅ | `BAAI/bge-reranker-v2-m3` revision `953dc6f…d41e` |
| Qwen candidate | ✅ | `Qwen/Qwen3-Reranker-0.6B` revision `e61197e…5473` |
| Runtime profile | ✅ | ONNX Runtime `1.28.0`; CPUExecutionProvider; dynamic QInt8; AVX2; max 1,024; batch 2 |
| BGE score contract | ✅ | Pair tokenizer → one classification Logit → sigmoid |
| Qwen score contract | ✅ | Frozen finance instruction → selected final-position no/yes Logits → softmax |
| Qwen graph reduction | ✅ | Full vocabulary output rewritten to `[batch, 2]` before quantization |
| Exact pair preflight | ✅ | 960 candidate-model pairs; BGE max 659, Qwen max 988; zero over 1,024 |
| BGE Runtime | ✅ | Final Config-bound fingerprint `c70d7085…81f5`; dynamic-QInt8 graph and tokenizer identities verified |
| Qwen Runtime | ✅ | Final Config-bound fingerprint `e6e48dcf…6eed`; reduced `[batch, 2]` graph and tokenizer identities verified |
| Deterministic rerank contract | ✅ | Score descending → source RRF rank ascending → Child ID ascending |
| Stable report contracts | ✅ | Runtime, Case trace, split metrics, gate, decision, Run ID, and canonical bytes |
| Formal held-out run | ✅ | Report `b406f4a4…a2de`; Run `8584b318…f0cd`; experiment commit `e883cd5d…1bb` |
| BGE held-out result | ✅ | Recall@10 `0.875`; MRR `0.645833`; NDCG@10 `0.695292`; delta `-0.000177`; failed strict NDCG gate |
| Qwen held-out result | ✅ | Recall@10 `0.875`; MRR `0.382440`; NDCG@10 `0.492358`; delta `-0.203111`; failed strict NDCG gate |
| Foundation decision | ✅ | `NO_RERANKER_PASSED`; selected candidate `null`; fallback `rrf` |
| Report validator | ✅ | `scripts/validate_m11_reranker_selection.py` recomputes identities, metrics, gates, decision, and provenance |
| Selection API | ✅ | `GET /api/v1/evaluations/reranker-selection/foundation` reuses live M10 Alias verification |
| Frozen Debug API | ✅ | `GET /api/v1/reranker/debug/cases/{case_id}` returns RRF/BGE/Qwen ranks and movement |
| Reranker Audit frontend | ✅ | Baseline/candidate gate rails, exact deltas, runtime, selectable Cases, three lanes, loading/error/empty/selected states |
| Unit verification | ✅ | Frontend 9 tests; full Python suite 181 tests |
| GitHub Actions | ✅ | Draft PR #11 run `30850376422` passed Frontend, Python, Contract drift, and Docker Compose |
| Product retrieval | ⬜ | Arbitrary query execution remains disabled |
| Production approval | ⬜ | Final test and third-company adversarial split remain unavailable |

## M12 Controlled Online Retrieval

| Capability | Status | Evidence |
|---|---|---|
| Frozen M12 Config | ✅ | `controlled-online-retrieval-v1`; fingerprint `3eae8032…d7c4` |
| Upstream identity gate | ✅ | M7 Corpus/Batch, M8 Qwen Runtime, M9 Index, M10 Report, and M11 Report fingerprints are cross-validated |
| Deterministic Query Router | ✅ | NFKC normalization plus bounded entity, language, document type, Route, absolute-date, `latest`, and As-Of resolution |
| Controlled company boundary | ✅ | Exactly one of AAPL/Apple or NVDA/NVIDIA is required |
| Safety boundary | ✅ | Investment advice, target price, and stock-prediction requests return `REFUSED` before retrieval |
| Deferred-route boundary | ✅ | `agentic_mixed` and `multimodal` are classified but return `ROUTE_DEFERRED` |
| Hard metadata filters | ✅ | BM25 and Dense share company, document, type, publication-window, and As-Of filters |
| Lazy selected-Qwen Runtime | ✅ | Exact M8 Runtime manifest, files, revisions, dependencies, AVX2, provider, ONNX contract, dimensions, and L2 normalization verified before use |
| Runtime failure state | ✅ | Missing or drifted local Runtime fails closed with HTTP `503`; API liveness is independent |
| Online SmartCN BM25 | ✅ | Arbitrary bounded queries execute Top 30 against the verified M9 Alias |
| Online Qwen Dense | ✅ | 1,024-d Qwen query vectors execute HNSW Top 30 / candidates 100 |
| Application-layer RRF | ✅ | Frozen M10 `k=60`, equal weights, deterministic tie break, and contribution provenance |
| Reranker boundary | ✅ | Neither M11 Cross-Encoder is loaded or executed; RRF order is retained |
| Search-hit integrity | ✅ | Every hit is revalidated against immutable Child, document, ChunkSet, embedding, index, and hard-filter identities |
| Context Compiler | ✅ | Child deduplication, Parent/neighbor expansion, six Evidence IDs, coverage, and 9,000 Unicode Budget Units |
| Controlled retrieval API | ✅ | `POST /api/v1/retrieval/query` with completed, clarification, refusal, deferred, `500`, and `503` states |
| Online Retrieval Workbench | ✅ | Router ledger, execution rail, three ranked lanes, RRF contributions, Context Inspector, timing, and capability disclosures |
| Real local runtime acceptance | ✅ | AAPL, NVDA, Apple As-Of, clarification, refusal, Agent-deferred, and multimodal-deferred requests executed through Compose |
| Unit verification | ✅ | Frontend 11 tests; full Python suite 194 tests |
| Temporal relation resolution | ⬜ | M12 applies publication/As-Of hard filters only; it does not traverse or reconcile `PROGRESSES` relations |
| Answer generation | ⬜ | M12 ends at a deterministic ContextPack and performs no answer-model call |
| Production approval | ⬜ | Final test, third-company adversarial split, concurrency, and SLA evidence remain unavailable |

## M13 Temporal / As-Of Resolution

| Capability | Status | Evidence |
|---|---|---|
| Frozen M13 Config | ✅ | `temporal-as-of-resolution-v1`; fingerprint `270a792b…b9a` |
| Immutable upstream gate | ✅ | M7 Corpus/Batch and M12 Controlled Retrieval identities are unchanged and cross-validated |
| Cutoff resolution | ✅ | Explicit As-Of, explicit `publishedTo`, and deterministic request reference-date fallback |
| Resolution modes | ✅ | `STATE_AS_OF`, `LATEST_STATE`, and `PROGRESSION_COMPARE` |
| Availability timeline | ✅ | `CURRENT`, `PRIOR`, `HISTORICAL`, `FILTERED_OUT`, and `FUTURE` roles |
| Current/prior policy | ✅ | Latest eligible Filing is current; progression queries add at most the prior eligible Filing |
| Future leakage boundary | ✅ | Later Filing IDs cannot enter eligible, retrieval, or applied relation scope |
| Evidence-backed path | ✅ | Every adjacent applied `PROGRESSES` edge resolves relation ID, source/target, Evidence Block, PDF page, covering Child IDs, and rationale |
| Honest relation semantics | ✅ | `PROGRESSES` is not mapped to correction, supersession, cancellation, or conflict resolution |
| Elasticsearch hard scope | ✅ | State/latest queries use current only; comparison queries use current plus prior |
| No-document boundary | ✅ | Cutoff before first Filing returns clarification before embedding or search |
| API and trace contract | ✅ | Response exposes Temporal Resolution, timing, capability boundary, and `TEMPORAL_AS_OF_RESOLVED` |
| Temporal Inspector frontend | ✅ | Cutoff/source, current/prior, availability timeline, future exclusion, relation Evidence, and `PROGRESSES ≠ SUPERSEDED` |
| Deterministic Eval Dataset | ✅ | 14 Cases: 9 Apple development, 5 NVIDIA held-out; Dataset fingerprint `a5987e80…88ef` |
| Deterministic Eval result | ✅ | 14/14 passed; selection/scope/path/Evidence accuracy `1.0`; future leakage `0.0`; fixed-corpus contract only |
| Local validator | ✅ | `scripts/validate_m13_temporal_asof.py` revalidates Corpus, Batch, Configs, immutable ChunkSets, Dataset, Report, and Run ID |
| Full quality gates | ✅ | Frontend 12 tests/build; Python 207 tests; Ruff/Pyright; M7/M10/M11/M12/M13 Validators; OpenAPI/TypeScript byte-stable |
| Compose and browser acceptance | ✅ | Rebuilt six-service stack; Apple/NVIDIA As-Of, no-document, 1280px/390px, no page overflow, and zero console logs verified |
| Answer generation | ⬜ | M13 still ends at Temporal Resolution plus ContextPack |
| Production approval | ⬜ | No third-company final test, generalized temporal-quality claim, concurrency, or SLA evidence |

## Product capabilities

The following PRD capabilities remain intentionally incomplete after M13:

| Capability | Status |
|---|---|
| Public-data ingestion | 🧪 Ten allowlisted documents through an explicit bounded CLI; no queue/job service |
| DocumentIR and PDF parsing | ✅ Deterministic PyMuPDF fast path only; no OCR/parser router |
| Deterministic Parent-Child Chunking | ✅ Text-only 10-K/10-Q filing profiles |
| Embedding and vector indexing | ✅ Selected Qwen vectors are published in a verified corpus index |
| Elasticsearch retrieval | ✅ Bounded AAPL/NVDA online BM25/Dense/RRF with server-owned provenance; no general-company or production approval |
| Temporal/version RAG | ✅ Source-backed `PROGRESSES` chronology, current/prior scope, and future exclusion for the two frozen event chains; correction/supersession semantics remain unavailable |
| Agent state machine and tools | ✅ M14 bounded four-tool state machine, deterministic event-return calculation, cancellation, and replayable SSE |
| Context Compiler | ✅ Deterministic text Parent/neighbor ContextPack with Temporal assumptions; no answer-model token budget |
| ResearchAnswer production generation and validation | ⬜ |
| PDF.js page navigation and Bounding Box highlighting | ⬜ |
| Selective multimodal analysis | ⬜ |
| Gold Dataset and RAG Eval | 🧪 M13 Temporal plus M14 Agent contract Evals; no third-company adversarial or final-test split |

## M14 Single Agent + Typed Tools + replayable SSE

| Capability | Status | Evidence |
|---|---|---|
| Frozen M14 Config | ✅ | `single-agent-tools-v1`; fingerprint `9a8c3734…41ce` |
| Frozen market snapshot | ✅ | Two public AAPL/NVDA filing-event windows; fingerprint `b832a073…2187` |
| Upstream identity gate | ✅ | M12 Controlled Retrieval, M13 Temporal Config, M7 Corpus, Agent Config, and market snapshot are cross-validated |
| Deterministic planner | ✅ | Explicit As-Of, company, benchmark, window, route, and intent boundary |
| Typed Tool Registry | ✅ | Exactly `search_documents`, `inspect_document_artifact`, `query_market_data`, and `calculate_event_return` |
| Evidence selection guard | ✅ | Current-Filing ranked Evidence plus share-repurchase lexical guard; fail-closed when unsupported |
| Deterministic event return | ✅ | Adjusted-close close-to-close calculation against SPY; no runtime market network |
| Tool budget and timeouts | ✅ | Four calls, two retrieval rounds, one rewrite, 60-second task cap, independent tool timeouts |
| Task Snapshot | ✅ | Strict Pydantic snapshot with plan, calls, events, result, capability boundary, and limitations |
| Replayable SSE | ✅ | Sequence cursor, `Last-Event-ID`, heartbeat, terminal close, duplicate/gap frontend reducer |
| Cancellation | ✅ | Cooperative cancellation preserves completed tools and stops subsequent calls |
| Agent Eval Dataset | ✅ | 12 Cases: 6 Apple development, 6 NVIDIA held-out; exact planner/tool arguments |
| Agent Eval result | ✅ | 12/12 passed; route/tool/argument/task metrics `1.0`; cancellation recovery `1.0` |
| Browser Agent workbench | ✅ | Tool Cards, state rail, SSE event tape, result ledger, failure/refusal/cancel states |
| Real local runtime acceptance | ✅ | NVIDIA and Apple tasks completed through rebuilt Compose API; no console errors |
| Full quality gates | ✅ | Frontend 23 tests/build; Python 228 tests; Ruff/Pyright; M13/M14 validators |
| Answer generation | ⬜ | M14 intentionally returns a validated tool result, not `ResearchAnswer` |
| Production approval | ⬜ | No third-company final test, restart durability, concurrency, or SLA evidence |

## M15 Structured Answer Generation + Validation

| Capability | Status | Evidence |
|---|---|---|
| Frozen Answer Config | ✅ | `structured-answer-validation-v1`; fingerprint `dd7dfee6…324c` |
| Provider-neutral boundary | ✅ | `AnswerProviderAdapter` receives only a structured `AnswerInputPack` |
| Honest offline provider | ✅ | `deterministic-offline-template-v1`; no model process, weights, cloud call, or runtime network |
| Structured ResearchAnswer | ✅ | Six required sections and six Claim-Level supported Claims |
| Provider locator restriction | ✅ | Provider cannot emit URL, page, Block, Quote, BBox, or calculation formula |
| Citation validation | ✅ | Claim completeness, duplicate rejection, and Evidence-ID allowlist |
| Numeric validation | ✅ | Percentage, currency, and standalone-number checks against cited Evidence |
| Temporal validation | ✅ | Supported ISO dates, As-Of future-document exclusion, and calculation-window ordering |
| Server-owned Citation resolution | ✅ | Deterministic document/calculation Citations resolved only after validation |
| Fail-closed result | ✅ | Rejected candidate never enters Snapshot `answer` or `citations` |
| Atomic SSE answer | ✅ | `generation.started`, `validation.completed`, six `citation.resolved`, then one `answer.completed`; no `answer.delta` |
| Snapshot and replay | ✅ | Refresh and SSE replay return identical answer/Citations without rerunning tools or provider |
| Answer Eval Dataset | ✅ | 10 Cases: 5 Apple development and 5 NVIDIA held-out; valid and adversarial mutations |
| Answer Eval result | ✅ | 10/10 passed; acceptance/rejection/resolution/detection metrics `1.0`; delta rate `0.0` |
| Frontend answer workbench | ✅ | Six sections, Claim cards, Citation disclosures, provider ledger, Validation ledger, and failure state |
| Real Compose acceptance | ✅ | Apple and NVIDIA tasks completed with 23 events, six Citations, and 60/60 checks |
| Responsive browser acceptance | ✅ | Explicit 1280px and 390px views had no page-level overflow; console clean |
| Full quality gates | ✅ | Frontend 24 tests/build; Python 237 tests; Ruff/Pyright; M14/M15 validators |
| Semantic/model-quality claim | ⬜ | Deterministic contract acceptance only; no generative-model or entailment evaluation |
| Production approval | ⬜ | No third-company final test, restart durability, concurrency, SLA, or production approval |

## M0 verification snapshot

Verified locally on 2026-07-31:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 1 test passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 5 tests passed |
| OpenAPI export and TypeScript generation | Passed |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| GitHub Actions run `30607159790` | Passed (4 jobs) |

Known non-blocking toolchain observations:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the `httpx` compatibility path.
- `pnpm peers check` reports an optional Vite/Rolldown WASM peer-version warning; normal install, lint, typecheck, test, and build pass.
- The successful GitHub Actions run emitted Node.js 20 deprecation notices for third-party actions and a non-fatal duplicate `setup-uv` cache reservation notice.
- A full `docker compose up -d --wait --wait-timeout 360` smoke run was attempted, but an external registry download ended with `EOF`. Compose validation and the Web/API/Worker image builds passed; full infrastructure startup smoke remains pending.

## M1 verification snapshot

Verified locally on 2026-07-31:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 2 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 10 tests passed |
| Fixture manifest parse | Passed |
| OpenAPI and TypeScript regeneration stability | Passed |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| Desktop browser interaction | Passed |
| 390px responsive overflow check | Passed |
| Browser console errors | None |
| GitHub Actions run `30842157683` | Passed Frontend, Python, Contract drift, and Docker Compose |
| GitHub Actions run `30617665673` | Passed (4 jobs) |

Known M1 boundaries:

- At the M1 commit, the research service was synchronous, immutable, and supported one
  documented query.
- At the M1 commit, the official filing opened externally and AlphaLens did not retain
  its bytes.
- The answer remains deterministic fixture data, not retrieval or model output.

## M2 verification snapshot

Verified locally on 2026-07-31:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 2 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 26 tests passed |
| OpenAPI and TypeScript regeneration stability | Passed |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| `docker compose up -d --wait --wait-timeout 360` | Passed; all six services healthy/running |
| Real Apple source verification | 963,934 bytes; SHA-256 `319e…a0d4` |
| Local ingestion | `STORED`, then `ALREADY_PRESENT` |
| MinIO ingestion | `STORED`, then `ALREADY_PRESENT` |
| Container Worker ingestion | `ALREADY_PRESENT` |
| Local and MinIO Range API | `206`, correct `Content-Range`, `%PDF-` prefix |
| Desktop browser interaction | Passed |
| 390px responsive overflow check | Passed; no horizontal overflow |
| Browser console errors | None |
| GitHub Actions run `30622799251` | Passed Frontend, Python, Contract drift, and Docker Compose |

Known M2 boundaries:

- Acquisition is an explicit CLI action, not a queued ingestion job.
- The Manifest catalog is intentionally limited to the vertical-slice dataset.
- PostgreSQL does not yet persist document, relation, job, or failure state.
- MinIO P0 assumes one controlled ingestion writer per source document.
- The API streams PDF content; PDF.js rendering and page highlighting are not present.
- The ResearchAnswer remains deterministic and performs no retrieval or model call.

Known non-blocking observation:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the `httpx`
  compatibility path.

## M3 verification snapshot

Verified locally on 2026-07-31:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 2 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 43 tests passed |
| OpenAPI and TypeScript regeneration stability | Passed; generated file hashes unchanged |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed; image contains PyMuPDF `1.28.0` and parser config |
| `docker compose up -d --wait --wait-timeout 360` | Passed; all six services healthy/running |
| Local parse | `STORED`, then `ALREADY_PRESENT` |
| MinIO parse | `STORED`, then `ALREADY_PRESENT` |
| Real Apple DocumentIR | 121 pages, 2,139 text Blocks, 910,348 bytes |
| Real Apple DocumentIR SHA-256 | `27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d` |
| Citation locator regression | PDF 22, pageIndex 21, printed 19, Block `...p0022_b0027`, two normalized Rects |
| Parse API through MinIO | `200 PARSED`, exact parser/config identity and IR Hash |
| PDF Range API through MinIO | `206`, correct `Content-Range`, `%PDF-` prefix |
| Desktop browser interaction | Passed |
| Desktop horizontal overflow | None; document width stayed within viewport |
| Browser console errors | None |
| GitHub Actions run `30628816733` | Passed Frontend, Python, Contract drift, and Docker Compose |

Known M3 boundaries:

- PyMuPDF is the only implemented parser; MinerU, OCR, Docling, table reconstruction,
  page images, and VLM fallback are intentionally absent.
- `parse_quality` is a deterministic structural health score, not semantic accuracy.
- PDF Page Labels are preserved only when the PDF defines a label map. The Apple file
  has no PDF label rules; printed page `19` is verified separately from the footer.
- Parser failures are machine-readable CLI outcomes but are not yet persisted as
  PostgreSQL jobs or failure history.
- The API exposes compact parse metadata, not the full 910 KB DocumentIR payload.
- PDF.js rendering and interactive BBox highlighting remain unimplemented.
- The ResearchAnswer remains deterministic Fixture data and performs no retrieval or
  model call.

Known non-blocking observation:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the `httpx`
  compatibility path.

## M4 verification snapshot

Verified locally on 2026-07-31:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 2 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 56 tests passed |
| OpenAPI and TypeScript regeneration stability | Passed; generated file hashes unchanged |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed; images include ChunkConfig and M4 code |
| `docker compose up -d --wait --wait-timeout 360` | Passed; all six services healthy/running |
| Local ChunkSet | `STORED`, then `ALREADY_PRESENT` |
| MinIO ChunkSet | `STORED`, then `ALREADY_PRESENT` |
| Chunk API state transition | `NOT_STARTED` before Worker; `CHUNKED` after verified write |
| ChunkConfig fingerprint | `31e07fd44cc95818b6d90100b3a3a89e20cfbe42f0824de647aa649758a7d7e8` |
| Real Apple ChunkSet SHA-256 | `bfc5b1219385a701b87dea23fe32328e3e2d4988d869eeba91d1f7268f73511c` |
| Real Apple ChunkSet | 2,423,112 bytes; 238 Parents; 394 Children |
| Child budgets | Maximum content 698; maximum contextualized 751 budget units |
| Boilerplate and coverage | 57 Blocks excluded; 344,095 / 344,095 included non-whitespace characters represented |
| Citation regression | Exactly one Child; PDF 22; pageIndex 21; Block `...p0022_b0027` |
| Desktop browser interaction | Passed; Context Units card displayed verified MinIO API values |
| Desktop horizontal overflow | None; document width equaled viewport width |
| 390px responsive overflow check | Passed; document width equaled 390px viewport |
| Browser console warnings/errors | None |
| GitHub Actions run `30832830488` | Passed Frontend, Python, Contract drift, and Docker Compose |
| GitHub Actions run `30636255199` | Passed Frontend, Python, Contract drift, and Docker Compose |

Known M4 boundaries:

- `unicode-budget-v1` is a deterministic boundary budget, not a model tokenizer.
- The real Apple DocumentIR contains no single text Block above the Child maximum, so
  forced-overlap behavior is verified by deterministic synthetic regressions rather
  than claimed from the Apple output.
- Heading fallback is heuristic because M3 does not preserve font/style hierarchy.
- Parent/Child IDs intentionally change when DocumentIR or ChunkConfig changes.
- Table and chart special handling remains unavailable because M3 emits no ArtifactIR
  table/chart objects.
- ChunkSet is generated by an explicit CLI; PostgreSQL job history, queues, and retries
  remain later work.
- No embedding, Elasticsearch indexing, retrieval, reranking, or model call occurs.

Known non-blocking observations:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the `httpx`
  compatibility path.
- The in-app browser captured the desktop result normally; its screenshot command timed
  out after applying a 390px viewport override. DOM geometry still verified no horizontal
  overflow, all M4 content was present, and the browser console remained clean.

## M5 verification snapshot

Verified locally on 2026-08-03:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 2 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 69 tests passed |
| OpenAPI and TypeScript generation | Passed |
| `docker compose config --quiet` | Passed |
| `docker compose up -d --build --wait --wait-timeout 420` | Passed; all six services healthy/running |
| Elasticsearch runtime | `8.19.0`; `analysis-smartcn` installed and health-gated |
| Candidate Registry fingerprint | `5983e3c6c8016717a99ea2ccdcfdd7515149f982e0e2792f4b6b787efbcdab00` |
| EmbeddingConfig fingerprint | `902266753f4d3e354fe16631125ba01849ff0a9cd566cbe05ef4806c6d4ef2c1` |
| Local EmbeddingSet | `STORED`, then `ALREADY_PRESENT` |
| MinIO EmbeddingSet | `STORED`, then `ALREADY_PRESENT` |
| Container Worker EmbeddingSet | `ALREADY_PRESENT` |
| Real Apple EmbeddingSet | 4,720,443 bytes; 394 × 1,024 vectors |
| Real Apple EmbeddingSet SHA-256 | `ab0d1ba6b24edb87d9f4cf258e3462c2a2aa0931dca4e7a34161cfac036b69db` |
| Vector shape | 0 zero vectors; L2 norm `0.9999999929`～`1.0000000082` |
| Duplicate vectors | 10 duplicate excess values, exactly matching 10 duplicate contextualized-content Hashes |
| IndexConfig fingerprint | `ece4d864403f95eb3a5561c0a70c9546d49b1a714be8f067a662bd6dc14ad5ae` |
| Index identity | `0b2a170efbaa2bff7d79932e538018ae3f17728ad6b1fa0f07b39ef53527114b` |
| Physical index | `alphalens_documents_v001_0b2a170efbaa` |
| Index manifest SHA-256 | `d6c1faeaeee16b3831894ad38da3e3cbd6ee9f3350119bf68236e42bfce35419` |
| Real Elasticsearch publish | `CREATED` / `SWITCHED`, then `ALREADY_PRESENT` / `ALREADY_CURRENT` |
| Indexed Child count | 394 / 394 |
| Mapping | `dynamic: strict`; SmartCN; 1,024-d cosine HNSW |
| SmartCN analyze smoke | `苹果 / 公司 / 股票 / 回 / 购 / 计划` tokens returned |
| Alias | `alphalens_documents_current` points only to the verified physical index |
| Index API | `INDEXED`; all structural verification flags true |
| Desktop browser interaction | Passed; M5 Index foundation card showed live API values |
| Desktop horizontal overflow | None; document width 1,265 within 1,280 viewport |
| 390px responsive overflow check | Passed; document width 375 within 390 viewport |
| Mobile Index card | 1,024 dimensions, 394 indexed, SmartCN, HNSW, and Current Alias visible |
| Browser console warnings/errors | None |
| GitHub Actions run `30758972025` | Passed Frontend, Python, Contract drift, and Docker Compose |
| GitHub Actions run `30750171779` | Passed Frontend, Python, Contract drift, and Docker Compose |

Known M5 boundaries:

- BGE-M3 and Qwen3-Embedding-0.6B are registry candidates only; neither model,
  tokenizer, or revision has been downloaded, selected, or evaluated.
- `deterministic_fixture` vectors validate cache, serialization, bulk indexing,
  Mapping, and Alias behavior only. They have no claimed semantic quality.
- The 10 duplicate vectors correspond exactly to 10 duplicate
  `contextualized_content_hash` occurrences; no distinct-text vector collision was
  observed.
- The exact-ID smoke check is an infrastructure check, not a retrieval relevance Eval.
- No user-facing BM25, Dense, Hybrid Retrieval, RRF, reranking, or answer generation
  uses the Elasticsearch index.
- Index manifests are deterministic CLI outputs and Mapping `_meta`; PostgreSQL job
  and publication history remain unimplemented.
- Interrupted orphan indexes require manual inspection and cleanup; the Worker never
  silently deletes or mutates an existing physical index.

Known non-blocking observation:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the `httpx`
  compatibility path.

## M6 verification snapshot

Verified locally on 2026-08-02:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 3 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 93 tests passed |
| OpenAPI and TypeScript generation | Passed |
| `docker compose config --quiet` | Passed |
| `docker compose up -d --build --wait --wait-timeout 420` | Passed; all six services healthy/running |
| Gold Dataset fingerprint | `66bf9b2dbb1a69ca3790501ecfe38dc72c12e4db3471d693e52ab654c8d335e0` |
| Gold Dataset | 20 cases; 20 required evidence spans; 20 Hard Negatives |
| Dataset slices | 16 English; 4 Chinese; all development |
| Artifact validation | Exact DocumentIR text and current Child coverage verified for all 40 labels; every Hard Negative is Child-separated from referenced Evidence |
| Lexical config fingerprint | `3b61aba17ebb8fa53faaf9f3e8ced9a8341ac8e8cb1b5f08a323a0a669e3e225` |
| Eval run ID | `99d346b5dfd852398ffd9123dbba7224aae1a905e6196ae94aae9a8b4d937b00` |
| Lexical aggregate | Recall@5 `0.75`; Recall@10 `0.80`; MRR `0.561667`; NDCG@10 `0.619589` |
| English slice | Recall@10 `1.0`; MRR `0.702083`; 0 zero-hit cases |
| Chinese slice | Recall@10 `0.0`; 4 zero-hit cases retained as failures |
| Candidate Registry fingerprint | `751b9b855746b4e3fe69b61365906875c0e98be088fddf562a5be5ea8db4ee10` |
| Candidate gate | `PENDING_HARD_NEGATIVE_EVAL`; Dataset foundation available; selection ineligible |
| Eval API | `200 FOUNDATION_READY`; Dataset/report/registry identities cross-verified |
| Desktop browser interaction | Passed; Eval card rendered live API values |
| 390px responsive overflow check | Passed; document width `375` within viewport `390` |
| Mobile Eval card | 293.6px wide; bilingual bars, metrics, and disclosures visible |
| Browser console warnings/errors | None |

Known M6 boundaries:

- The Dataset contains one company and one annual report, so no honest held-out
  production-selection result is possible.
- All 20 cases are development cases. Leakage validators are implemented, but
  held-out and adversarial corpora still require additional companies, documents,
  and event chains.
- The lexical baseline is an Eval-pipeline smoke Adapter, not the product retriever.
- Its aggregate metrics are measured and reproducible but are explicitly marked
  `retrieval_quality_claimable = false`.
- The four Chinese zero-hit cases are retained to expose the English-source,
  no-translation lexical boundary.
- BGE-M3 and Qwen3-Embedding-0.6B were not downloaded, revision-pinned, run, or
  selected. No Torch, Transformers, Sentence Transformers, CUDA, or GPU dependency
  was added.
- M5 deterministic Fixture vectors remain non-semantic and are not used for M6
  relevance scoring.
- Product BM25, Dense, Hybrid Retrieval, RRF, reranking, and generated answers remain
  unimplemented.

Known non-blocking observation:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the `httpx`
  compatibility path.

## M7 verification snapshot

Verified locally on 2026-08-03:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 4 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 110 tests passed |
| OpenAPI and TypeScript generation | Passed; generated contracts are stable |
| `uv run python scripts/validate_m7_temporal_foundation.py` | Passed |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| `docker compose up -d --wait --wait-timeout 420` | Passed; all six services healthy/running |
| Real Compose API health | `ok` |
| M6 Eval API | `FOUNDATION_READY` |
| M7 Temporal Corpus API | `TEMPORAL_CORPUS_READY` |
| Corpus fingerprint | `2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4` |
| Batch report fingerprint | `bc9f07c66edf15a3c350d02e25ee42b1c3cb5dae5e79b531455cfdea28d8007f` |
| Filing ChunkConfig fingerprint | `6f6a565d1d9685f2f33b2b7bb5c8177ea0b20a542b20105ad0aed0e35bed871e` |
| Temporal Dataset fingerprint | `3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d` |
| Corpus | 2 companies; 10 filings; 2 events; 8 `PROGRESSES` relations |
| Artifact rerun | 10 source, 10 DocumentIR, and 10 ChunkSet outcomes all `ALREADY_PRESENT` |
| Temporal Dataset | 16 cases; 21 Required Evidence; 16 Hard Negatives |
| Dataset split | 8 Apple development; 8 NVIDIA held-out |
| Dataset languages | 12 English; 4 Chinese |
| Relation evidence validation | All 8 Evidence Blocks verified in their source DocumentIR |
| Dataset artifact validation | All labels match exact Block text/page/range and current v2 Child coverage |
| Desktop browser interaction | Passed; AAPL/NVDA timeline switch and live Temporal card verified |
| 1280px responsive overflow check | Passed; no horizontal overflow |
| 390px responsive overflow check | Passed; document width `375`, Temporal card width `293.6` |
| Browser console warnings/errors | None |
| GitHub Actions run `30792942009` | Passed Frontend, Python, Contract drift, and Docker Compose |

Known M7 boundaries:

- The corpus has two companies and two share-repurchase event chains. A third
  isolated company or event chain is still required for an honest adversarial split.
- `PROGRESSES` means that a later filing reports a later state of the same program.
  It does not imply a field-level correction, legal supersession, or cancellation.
- NVIDIA held-out labels are frozen evaluation inputs and must not tune prompts,
  ChunkConfig, retrieval weights, thresholds, or model-selection policy.
- No production candidate model, tokenizer, revision, runtime, or weight was
  installed, downloaded, run, or selected.
- The M7 Dataset has no committed retrieval run. Corpus and held-out readiness are
  not Recall/MRR/NDCG quality results.
- No product BM25, Dense, Hybrid Retrieval, RRF, reranking, As-Of retrieval,
  Temporal RAG, generated answer, or model call was added.
- Corpus execution is an explicit bounded CLI. PostgreSQL job state, queues,
  persisted retries, and operational scheduling remain later work.

## M8 verification snapshot

Verified locally on 2026-08-03:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 5 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 144 tests passed |
| M8 API failure paths | 7 tests passed: missing/corrupt report, config drift, Dataset drift, gate drift, company-filter drift, and verified projection |
| OpenAPI and TypeScript regeneration | Passed; both generated artifacts remained byte-stable |
| `uv run python scripts/validate_m7_temporal_foundation.py` | Passed; immutable M7 Corpus/Dataset boundary unchanged |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| `docker compose up -d --wait --wait-timeout 420` | Passed; all six services healthy/running |
| Compose M8 API | `EMBEDDING_SELECTION_RECORDED`; Qwen `PASSED` at held-out Recall@10 `0.875`; BGE `FAILED` at `0.625` |
| Compose Nginx API proxy | Returned the same M8 status and decision |
| Container runtime imports | ONNX Runtime `1.28.0`; Transformers `4.57.6` |
| Desktop browser | 1280px; candidates side by side; no horizontal overflow |
| Mobile browser | 390px; candidates stacked; document width `375` within viewport |
| Frontend capability disclosure | `production approved: false`; final test/product retrieval unavailable; reranker not evaluated |
| Timeline regression | AAPL/NVDA switch passed |
| Browser console warnings/errors | None |

Known M8 boundaries:

- Qwen is selected only as the foundation candidate for a future immutable index.
  The current product-facing index audit still describes deterministic Fixture
  vectors and must not be relabeled as Qwen.
- The held-out observation contains one company and eight cases; there is no
  adversarial or unbiased final-test split.
- The local CPU cache-build throughput is not online latency, concurrency, GPU, or
  SLA evidence.
- Product BM25/Dense/Hybrid Retrieval, RRF, reranking, Temporal RAG, answer
  generation, and Citation quality evaluation remain unimplemented.
- Elasticsearch emitted its existing non-fatal default S3-region/inference startup
  warnings while reaching healthy status; API/Web/Worker behavior was unaffected.

## M9 verification snapshot

Verified locally on 2026-08-03:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 6 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 155 tests passed |
| M9 API failure paths | 4 tests passed: verified projection, missing report, live count drift, and unavailable Elasticsearch |
| M9 Worker tests | Verified idempotent publication, partial-corpus rejection, and existing-vector-only loading |
| `uv run python scripts/validate_m9_index_foundation.py` | Passed; M7/M8/M9 compact identities cross-validated |
| OpenAPI and TypeScript generation | Passed; `GET /api/v1/indexes/foundation` is present in generated contracts |
| Local M9 publication | `CREATED` / `SWITCHED`; 10 documents and 2,610 Children |
| Local M9 rerun | `ALREADY_PRESENT` / `ALREADY_CURRENT` with identical identities |
| Embedding Manifest | `82c1edabf78dd508…eb5478393b` |
| Index Report | `03fc8ac3955d4cc…0a88a608cc4` |
| Physical index | `alphalens_filings_v002_ca866c030b4e` |
| Alias | `alphalens_filings_foundation_current`; exactly one target |
| Elasticsearch count | Exactly 2,610 |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| `docker compose up -d --wait --wait-timeout 420` | Passed; all six services healthy/running |
| Compose M9 API | `FOUNDATION_INDEX_PUBLISHED`; Qwen selected model indexed |
| Compose Nginx API proxy | Returned the same M9 status and Alias |
| Desktop browser | M8 Selection Docket and M9 Index Docket rendered; no horizontal overflow |
| Browser console warnings/errors | None |
| Frontend capability disclosure | Index available; product retrieval/Hybrid/RRF/production approval unavailable |

Known M9 boundaries:

- The M9 Alias is a verified index foundation, not a product retrieval endpoint.
- The fixed ResearchAnswer still performs no retrieval or model call.
- No BM25/Dense candidate API, Hybrid Retrieval, RRF, reranker, online query
  latency, or retrieval quality result was added.
- The complete Child ID proof is generated by the bounded Worker publication;
  the API revalidates committed reports plus live Mapping, count, plugin, and Alias.
- M8 still contains only one held-out company and eight held-out cases.
- A third isolated company/event chain remains required for an adversarial split.

## M10 verification snapshot

Verified locally on 2026-08-03:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 7 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 168 tests passed |
| `uv run python scripts/validate_m10_hybrid_retrieval.py` | Passed; Config, Report, Dataset, M9 Index, metrics, RRF, and commit identities validated |
| Retrieval Config fingerprint | `7ca82b05dadfdcd7…7751d` |
| Report fingerprint | `19dfa4863fbd27e4…f759f` |
| Run ID | `17865974c0a3f017…382e2` |
| Experiment commit | `74d0c705db1e8c16909a0c96059e81798eba5b81` |
| Real index | `alphalens_filings_v002_ca866c030b4e`; 2,610 Children |
| Real Alias | `alphalens_filings_foundation_current`; one verified target |
| Held-out BM25 | Recall@10 `0.750000`; MRR `0.458333`; NDCG@10 `0.470754` |
| Held-out Dense | Recall@10 `0.875000`; MRR `0.437829`; NDCG@10 `0.548260` |
| Held-out RRF | Recall@10 `0.875000`; MRR `0.703125`; NDCG@10 `0.695469` |
| M10 gate | Passed; Chinese Recall@10 `0.50`; HN outrank `0.25`; 1 RRF Zero-Hit |
| M10 summary API | `HYBRID_RETRIEVAL_EVALUATED` against the live Alias |
| M10 Debug API | `FROZEN_RETRIEVAL_REPLAY`; BM25/Dense/RRF lists and contribution terms present |
| `docker compose config --quiet` | Passed |
| Compose runtime | Web, API, Worker, PostgreSQL, Elasticsearch, and MinIO running; API and Elasticsearch healthy |
| Browser interaction | Selectable AAPL/NVDA Debug Case changed all three ranked lanes |
| Browser overflow | No horizontal overflow in the inspected 591px workbench viewport |
| Browser console errors | None |

Known M10 boundaries:

- M10 executes real retrieval only in the bounded formal Worker experiment.
  Public API responses replay the frozen report and do not execute arbitrary
  online user queries.
- The fixed M1 ResearchAnswer still performs no retrieval or model call.
- No Cross-Encoder reranker, Context Compiler, As-Of resolver, answer generation,
  PDF.js renderer, or multimodal path is enabled.
- Timings are totals from one local 16-Case experiment, not online p95/p99,
  concurrency, GPU, or SLA evidence.
- The held-out set contains one NVIDIA company/event chain. A third isolated
  company and untouched final-test split remain required for unbiased claims.

## M11 verification snapshot

Verified locally on 2026-08-03:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 9 tests passed, including failed-gate, selected-state, and unavailable-state UI |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 181 tests passed |
| `uv run python scripts/validate_m7_temporal_foundation.py` | Passed; frozen Corpus/Dataset identities unchanged |
| `uv run python scripts/validate_m10_hybrid_retrieval.py` | Passed; source RRF run unchanged |
| `uv run python scripts/validate_m11_reranker_selection.py` | Passed; Config, Report, metrics, gates, decision, Run ID, and provenance valid |
| OpenAPI and TypeScript regeneration | Byte-stable after regeneration |
| M11 Config fingerprint | `02aee291d90c6d3…b4bbd7` |
| M11 Report fingerprint | `b406f4a4357bb119…9a2de` |
| M11 Run ID | `8584b318b4412d32…abf0cd` |
| Experiment commit | `e883cd5da88e39fac9747bd5d3cee4dbed9411bb` |
| Pair preflight | 960 total; BGE max 659; Qwen max 988; zero truncation |
| Held-out RRF baseline | Recall@10 `0.875`; MRR `0.703125`; NDCG@10 `0.695469` |
| Held-out BGE | Recall@10 `0.875`; MRR `0.645833`; NDCG@10 `0.695292`; delta `-0.000177`; failed |
| Held-out Qwen | Recall@10 `0.875`; MRR `0.382440`; NDCG@10 `0.492358`; delta `-0.203111`; failed |
| M11 decision | `NO_RERANKER_PASSED`; selected `null`; fallback `rrf` |
| Direct Compose API | Summary and Debug endpoints returned `200` |
| Nginx proxy API | Summary and Debug endpoints returned the same `200` states |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| `docker compose up -d --wait --wait-timeout 420` | Passed; all six services healthy |
| Browser interaction | Reranker Case changed from NVIDIA to Apple and refreshed all three frozen lanes |
| Browser overflow | No horizontal overflow at inspected 591px and 390px viewports |
| Browser console warnings/errors | None |
| GitHub Actions run `30850376422` | Passed Frontend, Python, Contract drift, and Docker Compose |

Known M11 boundaries:

- Neither reranker is selected or enabled. RRF remains the explicit fallback.
- BGE's `-0.000177` NDCG delta was not rounded into a pass and the frozen gate
  was not relaxed after observing held-out scores.
- The API replays the bounded formal run and does not load either Cross-Encoder
  or execute an arbitrary query.
- The runtime observations cover 480 pairs per model on one local CPU profile;
  they are not online latency, concurrency, GPU, p95/p99, or SLA evidence.
- The held-out split still contains one NVIDIA company/event chain. There is no
  third-company adversarial split or untouched final test.
- The fixed M1 ResearchAnswer remains independent of retrieval and performs no
  model call.

## M12 verification snapshot

Verified locally on 2026-08-03:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 11 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 194 tests passed |
| `uv run python scripts/validate_m12_controlled_retrieval.py` | Passed; M7-M11 identities, M10 parameter parity, Config freeze, and six routing probes validated |
| OpenAPI and TypeScript regeneration | Byte-stable after regeneration |
| M12 Config fingerprint | `3eae80327f9674bb…187ed7c4` |
| Selected Qwen Runtime | `cc00e3edc93849cde…d4ad501d67`; loaded lazily and verified in the API container |
| M9 search target | `alphalens_filings_v002_ca866c030b4e` through `alphalens_filings_foundation_current` |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| `docker compose up -d --wait --wait-timeout 420` | Passed; all six services healthy/running |
| AAPL arbitrary query | `ONLINE_RETRIEVAL_COMPLETED`; 30 BM25, 30 Dense, 30 RRF, and 6 Evidence IDs |
| NVDA arbitrary query | `ONLINE_RETRIEVAL_COMPLETED`; four hard-filtered filings and three live lanes |
| Apple As-Of query | `temporal_rag`; As-Of `2025-05-02`; four applicable filings |
| Clarification | `CLARIFICATION_REQUIRED`; zero lanes and no ContextPack |
| Investment-advice boundary | `REFUSED`; zero lanes and no ContextPack |
| Agent/multimodal boundaries | Both returned `ROUTE_DEFERRED`; no retrieval or tool/model execution |
| Browser desktop | 1280px; three lanes, RRF contributions, and Context Inspector verified; page width equals client width |
| Browser mobile | 390px viewport; document width `375`; three lanes and Context Inspector rendered without page-level horizontal overflow |
| Browser console warnings/errors | None |

Known M12 boundaries:

- The online corpus is intentionally limited to ten public AAPL/NVDA filings.
- `temporal_rag` currently means deterministic date interpretation and hard
  publication/As-Of filtering. It does not yet resolve event relations,
  reconcile successive filing states, or distinguish correction/supersession.
- The first executable request pays the local Qwen Runtime load cost. Observed
  single-request timings are not p95/p99, concurrency, GPU, or SLA evidence.
- Neither failed M11 reranker is loaded or executed.
- The ContextPack uses deterministic Unicode Budget Units, not exact answer-model
  tokens, and M12 does not generate a ResearchAnswer.
- The company-held-out evaluation still has no third isolated company/event
  chain or untouched final-test split.
- Production approval and broad retrieval-quality claims remain false.

Known non-blocking observation:

- Current Starlette/FastAPI TestClient emits a deprecation warning about the
  `httpx` compatibility path.

## M13 verification snapshot

Verified locally on 2026-08-03:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 12 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 207 tests passed |
| M7/M10/M11/M12 Validators | Passed; all frozen upstream identities unchanged |
| `uv run python scripts/validate_m13_temporal_asof.py` | Passed; Config, Corpus, Batch, immutable ChunkSets, Dataset, Report, Run ID, and 14 Cases validated |
| OpenAPI and TypeScript regeneration | Byte-stable after regeneration |
| M13 Config fingerprint | `270a792b8865c620…371098b9a` |
| M13 Dataset fingerprint | `a5987e8095edcd07…1064f1df88ef` |
| M13 Report fingerprint | `92031f4fd0b3ebbd…4cb29a64bce1` |
| M13 Run ID | `9918f2694c18ac36…55145473b7f6` |
| Deterministic Eval | 14/14 passed; current/prior/eligible/retrieval/path/Evidence accuracy `1.0`; future leakage `0.0` |
| `docker compose config --quiet` | Passed |
| `docker compose build web api worker` | Passed |
| `docker compose up -d --wait --wait-timeout 420` | Passed; all six services healthy |
| Apple compare As-Of `2025-05-02` | Current Q2, prior Q1, two-document hard scope, two future excluded, three Evidence-backed edges |
| NVIDIA compare As-Of `2024-08-28` | Current Q2, prior Q1, two-document hard scope, two future excluded, one Evidence-backed edge |
| Apple state As-Of `2025-05-02` | Current Q2 only in retrieval; prior remains audit metadata |
| Cutoff before first Filing | `CLARIFICATION_REQUIRED`; zero embedding, BM25, Dense, RRF, or ContextPack execution |
| Browser desktop | 1280px; Temporal Inspector, six-node timeline, current/prior, future nodes, three relation Evidence cards; no page overflow |
| Browser mobile | 390px viewport / 375px document; Temporal Inspector width `337.6px`; no page-level horizontal overflow |
| Browser console warnings/errors | None |

Observed API timings were individual local requests, not benchmark or SLA
evidence. The first rebuilt Apple request included one-time Qwen Runtime loading
(`~14.75s` total); warmed NVIDIA compare and Apple state requests were
approximately `2.21s` and `1.56s`.

Known M13 boundaries:

- The event graph contains only AAPL and NVDA share-repurchase
  `PROGRESSES` chains.
- `PROGRESSES` means a later Filing reports a later observation; it does not
  prove legal supersession or a field-level correction.
- Correction, cancellation, conflict resolution, answer generation, Agent
  tools, PDF.js interaction, and multimodal inference remain disabled.
- The 14-Case result is a deterministic fixed-corpus contract acceptance set,
  not generalized temporal-reasoning quality.
- A third isolated company/event chain and untouched final-test split remain
  required before unbiased claims.

## M14 verification snapshot

Verified locally on 2026-08-04:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 23 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 228 tests passed; one known TestClient deprecation warning |
| `uv run python scripts/validate_m13_temporal_asof.py` | Passed; frozen M13 identities unchanged |
| `uv run python scripts/validate_m14_single_agent.py` | Passed; Config, market snapshot, Dataset, Report, Run ID, exact plans/tools/arguments, cancellation and replay validated |
| OpenAPI and TypeScript regeneration | Byte-stable after regeneration |
| M14 Agent Config fingerprint | `9a8c373ae47e9466…8085c00941ce` |
| M14 market snapshot fingerprint | `b832a073887247db…13966a92187` |
| M14 Dataset fingerprint | `f6f582defca6013d…ed5a5433efb11baafe4d0a9e` |
| M14 Report fingerprint | `ef06cb83d3ab7c3d…84d67052e6b8f0e` |
| M14 Run ID | `c39f363547f15aba…4405f0276b3ef82` |
| Deterministic Agent Eval | 12/12 passed; route/tool/argument/task metrics `1.0`; over-limit and invalid-call rates `0.0`; cancellation recovery `1.0` |
| NVIDIA Compose task | Four tools completed; NVDA `-4.97%`, SPY `0.96%`, excess `-5.93%`, 2024-08-28 through 2024-08-30, Evidence `E1` / PDF 20 |
| Apple Compose task | Four tools completed; AAPL `-3.33%`, SPY `-1.40%`, excess `-1.93%`, 2025-05-02 through 2025-05-06, Evidence `E1` / PDF 25 |
| Cancellation acceptance | Search result preserved; remaining three tools stayed pending; terminal Snapshot and replay contained no duplicate execution |
| Snapshot/SSE refresh acceptance | 15 events after refresh; duplicate count `0`; no sequence gap |
| Browser desktop | 1280px; completed, clarification, refusal, failure and cancellation states accepted; no page-level overflow |
| Browser mobile | 390px viewport / 375px document; no page-level horizontal overflow |
| Browser console warnings/errors | None |
| `docker compose config --quiet` | Passed |
| Rebuilt Compose stack | Web, API, Worker, PostgreSQL, Elasticsearch and MinIO healthy |

Known M14 boundaries:

- The planner and CI/demo Answer behavior remain deterministic rather than a
  live cloud-model claim.
- The task/event repository is process-local; browser refresh and SSE reconnect
  work, but API restart durability is not implemented.
- Runtime market data is limited to the committed AAPL/NVDA snapshot and is not
  a general market-data service.
- The Agent returns a validated tool result, not a generated ResearchAnswer.
- Four tools and twelve acceptance Cases prove the frozen contract only, not
  generalized autonomous-Agent quality.
- No third-company final split, concurrency/SLA evidence, investment advice, or
  production approval exists.

## M15 verification snapshot

Verified locally on 2026-08-04:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 24 tests passed |
| `pnpm build` | Passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 237 tests passed; one known TestClient deprecation warning |
| `uv run python scripts/validate_m14_single_agent.py` | Passed; all M14 identities and acceptance results unchanged |
| `uv run python scripts/validate_m15_answer_validation.py` | Passed; Config, Dataset, Report, Run ID, ten Cases, and aggregate metrics validated |
| OpenAPI and TypeScript regeneration | Byte-stable after regeneration |
| M15 Answer Config fingerprint | `dd7dfee670b659b…04ca4a6e7324` |
| M15 Dataset fingerprint | `72067fd920003298…8fb9869776187` |
| M15 Report fingerprint | `896e45a96108ab6b…fe37f0adff3e6` |
| M15 Run ID | `6dc235830b80ab9f…2293b3160219f` |
| Deterministic Answer Eval | 10/10 passed; valid acceptance, invalid rejection, Citation resolution, numeric/temporal detection, and locator rejection `1.0`; answer-delta rate `0.0` |
| NVIDIA Compose task | 23 events; 6 Claims; 6 Citations; 60/60 checks; excess `-5.93%`; final `answer.completed` |
| Apple Compose task | 23 events; 6 Claims; 6 Citations; 60/60 checks; excess `-1.93%`; final `answer.completed` |
| Snapshot/SSE replay | Identical events, answer, and Citations; no tool/provider re-execution and no `answer.delta` |
| Browser desktop | Explicit 1280px viewport / 1265px document; six Claims and 60 checks; no page-level overflow |
| Browser mobile | Explicit 390px viewport / 375px document; answer, Claims, Event Tape, and Validation ledger fit without page-level overflow |
| Browser console warnings/errors | None |
| `docker compose config --quiet` | Passed |
| Rebuilt Compose stack | Web, API, Worker, PostgreSQL, Elasticsearch, and MinIO healthy |

Known M15 boundaries:

- The default Answer Provider is deterministic and offline. No cloud or local
  generative model was evaluated.
- Validators check supported structured values and locators, not semantic
  entailment of arbitrary prose.
- The task/event repository remains process-local; API restart durability is
  not implemented.
- PDF.js page navigation and BBox highlighting are not connected to M15
  Citations yet.
- Multimodal Evidence, a third-company final split, concurrency/SLA evidence,
  and production approval remain unavailable.

## M16 PDF Citation Navigator

| Capability | Status | Evidence |
|---|---|---|
| URL-owned Citation selection | ✅ | `?citation=<id>` accepts only IDs in the validated Task Snapshot and safely replaces missing/unknown IDs |
| Strict PDF locator | ✅ | Exact same-origin content path, page/index parity, non-empty valid normalized BBoxes, no provider calculation metadata |
| Document identity gate | ✅ | Metadata content availability and `contentUrl` equality are required before PDF.js loads |
| Lazy PDF.js runtime | ✅ | Initial JS `440.38 KB`; independent PDF runtime `468.42 KB`; Worker emitted separately |
| Nginx Worker delivery | ✅ | `.mjs` served as `application/javascript`; real Worker and PDF load accepted through Compose |
| Single-page rendering | ✅ | NVIDIA FY2025 Q2 Form 10-Q PDF `20 / 80` rendered from immutable content API |
| BBox projection | ✅ | Six M3 top-left normalized rectangles rendered as percentage overlays |
| Page and zoom navigation | ✅ | 75/100/125/150%; page 21 hides overlays; return to PDF 20 restores them |
| Calculation Evidence | ✅ | `C1` uses a separate deterministic ledger and does not load PDF.js |
| Failure states | ✅ | Invalid locator, metadata mismatch, unavailable content, load/render failure, and no-Citation states fail closed |
| Lifecycle ownership | ✅ | Loading/render cancellation and one loaded-document destruction path are covered by tests |
| Responsive acceptance | ✅ | 1280px and 390px root widths matched scroll widths; rail/Viewer overflow stayed internal |
| Browser acceptance | ✅ | Route refresh restored Citation/page; console warning/error lists were empty |
| Full quality gates | ✅ | 42 frontend tests, 237 Python tests, all M7/M10-M15 Validators, build, and Compose config passed |
| Contract stability | ✅ | OpenAPI JSON and generated TypeScript were byte-stable after regeneration |
| Human-readable acceptance | ✅ | `docs/eval/M16-pdf-citation-navigation.md` |
| Multimodal analysis | ⬜ | OCR/VLM/page-image Artifact fallback remains a later milestone |
| Restart durability | ⬜ | Task/Event/Job state remains process-local until M17 |
| Production approval | ⬜ | No third-company final split, concurrency/SLA gate, or production approval |

## M16 verification snapshot

Verified locally on 2026-08-04:

| Check | Result |
|---|---|
| `pnpm lint` | Passed |
| `pnpm typecheck` | Passed |
| `pnpm test` | 42 tests passed |
| `pnpm build` | Passed; lazy application/PDF chunks emitted |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 237 tests passed; one known TestClient deprecation warning |
| Frozen M7/M10-M15 Validators | Passed; all upstream identities unchanged |
| OpenAPI and TypeScript regeneration | Byte-stable after regeneration |
| Rebuilt Compose stack | All six services reached healthy/running acceptance state |
| PDF runtime | NVIDIA PDF 20/80, six overlays, real Worker, immutable content API |
| Desktop | 1280px viewport / 1265px root; no page-level overflow at 100% or 150% zoom |
| Mobile | 390px viewport / 375px root; Citation rail and PDF scroll remained internal |
| Route and mode | Refresh restored PDF Citation; `C1` switched to Calculation ledger |
| Browser console warnings/errors | None |

Known M16 boundaries:

- The Answer Provider remains deterministic and offline; no arbitrary LLM
  faithfulness claim is introduced.
- PDF.js validates an already-resolved locator visually; it is not a new OCR,
  parser, table reconstruction, or multimodal extraction pipeline.
- The task/event repository remains process-local, so an API restart still
  removes Task Snapshots and SSE history.
- Correction/supersession comparison, third-company final testing,
  concurrency/SLA evidence, and production approval remain unavailable.

## M17 Durable Task and Job Execution

| Capability | Status | Evidence |
|---|---|---|
| PostgreSQL schema | ✅ | Alembic `0001_durable_tasks_jobs`; Task, Tool Call, Event, Job, and Attempt tables |
| Atomic Task creation | ✅ | Task + `task.created` + Job commit in one transaction |
| Independent Worker | ✅ | API owns no Agent thread pool in Compose; Worker claims the PostgreSQL Job |
| Claim and lease | ✅ | `FOR UPDATE SKIP LOCKED`, lease token, heartbeat, and lease-fenced checkpoint |
| Execution semantics | ✅ | Explicit at-least-once; no exactly-once claim |
| Tool recovery | ✅ | Completed checkpoints immutable/revalidated; uncommitted running Tool alone receives retry count |
| Retry exhaustion | ✅ | Maximum three Job attempts; expired final leases and failures become stable terminal rows |
| Durable cancellation | ✅ | Queued cancellation: 0 attempts/0 Tools; running cancellation: current Tool checkpoint then stop |
| Idempotency | ✅ | Same key/payload reuses Task; changed payload returns 409; no-key requests remain distinct |
| Durable Snapshot/SSE | ✅ | PostgreSQL reconstruction, bounded history, cursor replay, and API restart persistence |
| Snapshot consistency | ✅ | Single SQL statement for Task/Tool/Event projection; 5,177 concurrent reads, zero failures |
| Worker crash recovery | ✅ | Attempt 1 `LEASE_LOST`; attempt 2 completed; recovery count 1; 26 ordered Events; 6 Citations |
| Dual Worker exclusion | ✅ | Two live Workers produced one lease owner and one Attempt row for the accepted Job |
| API restart in flight | ✅ | Worker continued independently; final Task had 23 Events and 6 Citations |
| Frontend durability UI | ✅ | Job/Attempt/Recovery strip, Tool retries, durable SSE and lease-fenced disclosures |
| Full quality gates | ✅ | 42 frontend tests, 252 Python tests, M7/M10-M15/M17 Validators, builds, Ruff, Pyright, Compose config |
| Human-readable acceptance | ✅ | `docs/eval/M17-durable-task-execution.md` |
| SQL market tool / chart | ⬜ | M18 owns PostgreSQL market templates, additional windows, and ECharts |
| Production approval | ⬜ | No throughput/SLA gate, third-company final split, or production approval |

## M17 verification snapshot

Verified locally on 2026-08-05:

| Check | Result |
|---|---|
| `pnpm lint` / `typecheck` / `build` | Passed |
| `pnpm test` | 42 tests passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 252 tests passed; one known TestClient deprecation warning |
| Frozen M7/M10-M15 Validators | Passed; upstream identities unchanged |
| M17 PostgreSQL/Worker Validator | Passed with six concurrent Snapshot readers |
| Real crash Task | `task_516caaed1b854993ac0fddb47c0535eb`; two attempts; recovered and completed |
| API restart Task | `task_2d46a51c52cb4b6e8f781dd6c2004b82`; Worker continued to completion |
| OpenAPI and TypeScript generation | Regenerated and typechecked |
| Compose configuration | Passed |
| Browser desktop | `1280 x 900`; root/body `1265 / 1265`; recovered Task, 26 Events, PDF 20 and six overlays restored |
| Browser mobile | `390 x 844`; root/body `375 / 375`; intentional rails remained internally scrollable |
| Browser console warnings/errors | None at desktop or mobile breakpoint |

Known M17 boundaries:

- Job semantics are at-least-once. The current Tools are read-only or
  deterministic/idempotent; non-idempotent external write Tools remain out of
  scope.
- The market tool still reads a committed deterministic snapshot. PostgreSQL
  market/calendar tables and parameterized read-only SQL belong to M18.
- Recovery is accepted for the single-node Compose architecture; no measured
  queue throughput, SLA, autoscaling, distributed consensus, or multi-region
  claim is introduced.
- The Answer Provider remains deterministic and offline, and the corpus remains
  the two-company foundation rather than the PRD final data scope.

## M18 Research Controls, SQL Market Tool, and Chart

| Capability | Status | Evidence |
|---|---|---|
| Structured controls | ✅ | Company, date range, As-Of, event/document type, benchmark, and 5/10/20/custom window jointly submitted |
| Submitted/normalized audit | ✅ | PostgreSQL Snapshot exposes original `submittedFilters`, normalized QueryBundle, field sources, warnings, and final Metadata Filter |
| Scope enforcement | ✅ | Company/date/document contradictions and unsupported values fail closed rather than acting as display-only labels |
| Market schema | ✅ | Alembic `0002_research_sql_market`; datasets, instruments, sessions, prices, event anchors, and query audits |
| SQL template boundary | ✅ | One server-owned parameterized `aligned_adjusted_close_window_v1` template; no user SQL identifiers/source |
| Reader-role isolation | ✅ | `alphalens_market_reader`; read-only transaction, no DML/DDL/schema/database/temp privileges |
| Query guards | ✅ | Local statement timeout, 64-row cap, append-only audit, retry ledger, and redacted public errors |
| Event windows | ✅ | Presets 5/10/20 plus bounded custom 1-20; deterministic baseline, aligned-session, and missing-data policy |
| Calculation Evidence | ✅ | Start/end prices, benchmark, adjustment, formula, query audit, missing-session policy, and server series |
| ECharts | ✅ | Price/cumulative/excess modes, tooltip, DataZoom, event/window markers, keyboard/assistive text, and failure isolation |
| Task rerun | ✅ | New child Task preserves submitted request, root lineage, and independent durable execution |
| Failed-step retry | ✅ | New child Task reuses only revalidated completed checkpoints and emits `tool.reused` |
| History and Trace UX | ✅ | Operation, lineage, attempts, filters, outcome, Trace ID, terminal refresh, and navigation |
| Responsive acceptance | ✅ | Desktop and 390px Controls/History/QueryBundle/Chart/PDF with no page-level overflow |
| Full quality gates | ✅ | 52 frontend tests, 278 Python tests, M7/M9-M15/M17/M18 Validators, builds, Ruff, Pyright, Compose config |
| Contract stability | ✅ | OpenAPI JSON and generated TypeScript byte-stable after regeneration |
| Human-readable acceptance | ✅ | `docs/eval/M18-research-controls-sql-market-chart.md` |
| Correction-aware resolution | ✅ | M19 completed a separate real TransUnion correction/supplement chain without changing M18 identities |
| Production approval | ⬜ | Final corpus, security/performance gates, and production approval remain M21-M23 |

## M18 verification snapshot

Verified locally on 2026-08-05:

| Check | Result |
|---|---|
| `pnpm lint` / `typecheck` / `build` | Passed |
| `pnpm test` | 52 tests passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 278 tests passed; one known TestClient deprecation warning |
| Frozen M7/M9-M15 Validators | Passed; upstream identities unchanged |
| M17 durability Validator | Passed against Alembic revision `0002_research_sql_market` |
| M18 SQL/controls Validator | Passed; reader-role restrictions, 20-day Task, timeout, rerun, retry, and two reused checkpoints |
| M18 Controls Config | `e7c39bafbf328a1e…f1399c783b807b15` |
| Market seed | `a424ba5ade85954b…9310f929ae8d0c`; 231 price rows |
| Apple 20-session browser Task | AAPL `-1.65%`, SPY `4.58%`, excess `-6.23%`; 36/64 SQL rows |
| Rerun browser Task | New `RERUN` child; parent/root restored; History terminal status refreshed |
| Retry browser Task | New `RETRY_FAILED_STEP` child; target `call_03_query_market_data`; two `tool.reused` Events |
| Chart modes | Price, Cumulative Return, and Excess Return activated with `aria-pressed=true` |
| Desktop | `1280 x 900`; root/body `1265 / 1265`; no page-level overflow |
| Mobile | `390 x 844`; root/body `375 / 375`; Controls, History, QueryBundle, Chart, and PDF fit |
| Browser console warnings/errors | None |
| OpenAPI and TypeScript regeneration | Byte-stable after regeneration |
| `docker compose config --quiet` | Passed |

Known M18 boundaries:

- PostgreSQL market data is a committed immutable offline fixture, not a live
  data feed or complete benchmark universe.
- The Answer Provider remains `deterministic-offline-template-v1`; no cloud or
  local generative model was evaluated.
- Browser charts consume server-owned series and do not perform authoritative
  return calculation.
- The accepted corpus remains two companies and ten filings, below the PRD final
  data scope.
- Selective multimodal Evidence, final corpus, performance/security approval,
  and document operations remain M20-M23.

## M19 Correction-Aware Temporal RAG

| Capability | Status | Evidence |
|---|---|---|
| Real correction chain | ✅ | Official TransUnion Q3 2023 10-Q, 10-Q/A Amendment No. 1, and Q3 2024 confirmation |
| Immutable artifacts | ✅ | Three strict Manifests, verified PDFs, DocumentIR, `parent-child-corrections-v1` ChunkSets, and MinIO content |
| Separate compatibility boundary | ✅ | Frozen M7/M13 corpus/resolver unchanged; correction corpus and policy have independent identities |
| Version statuses | ✅ | `APPLICABLE`, `PARTIALLY_CORRECTED`, `SUPERSEDED`, `CORRECTION`, `CONFLICTED`, `UNKNOWN` |
| Relation semantics | ✅ | `CORRECTS`, `SUPERSEDES`, `SUPPLEMENTS`, `CANCELS`, `REFERENCES`; field/document scope |
| Effective-value resolver | ✅ | Documents frozen by As-Of before deterministic old/new/adopted resolution |
| Field-level preservation | ✅ | Original revenue `$968.7m` remains citable because it is outside explicit correction scope |
| Conflict policy | ✅ | Equal-precedence incompatible values return `CONFLICTED`; no adopted value or array-order merge |
| Stable Evidence validation | ✅ | Eight locators cross-check Manifest, DocumentIR, page, Block, quote, BBox, Child coverage, and values |
| Correction API | ✅ | Bounded query plus frozen Eval foundation endpoints; unsupported scope fails closed |
| Timeline and field redline | ✅ | `$495.0m → $414.0m → $414.0m`, `-$81.0m`, status and relation rationale |
| Dual PDF comparison | ✅ | Shared zoom/page offset, independent server-owned BBoxes, source actions, and mobile internal scroll |
| Failure paths | ✅ | Missing As-Of clarification, before-source no-document, unsupported company, conflict, and render/load states |
| Frozen Eval | ✅ | 12/12 Cases; all listed accuracies `1.0`; future leakage `0.0` |
| AC-02 | ✅ | Human-readable acceptance in `docs/eval/M19-correction-aware-temporal-rag.md` |
| Answer-model boundary | ✅ | `answer_model_enabled=false`; correction query is deterministic and bounded |
| Production approval | ⬜ | One real company chain and manual core-field labels do not satisfy final scale or production approval |

## M19 verification snapshot

Verified locally on 2026-08-05:

| Check | Result |
|---|---|
| `pnpm lint` / `typecheck` / `build` | Passed |
| `pnpm test` | 14 files / 57 tests passed |
| `uv run ruff check .` | Passed after one import-order fix |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 299 tests passed; one known TestClient deprecation warning |
| M19 corpus/config builder | Deterministic corpus `8bead05d…fa0d2e`; config `6588055a…bbb153` |
| M19 Eval builder | Dataset `e670a286…bb3ced`; report `3e0dc5a2…39ad99f`; 12/12 passed |
| Frozen M7/M9-M15/M17/M18 Validators | Passed; upstream identities and decisions unchanged |
| M19 Validator | `M19_CORRECTION_TEMPORAL_RAG_VALID`; three PDF range probes returned `206` |
| OpenAPI and TypeScript generation | Byte-stable across two consecutive generations |
| Desktop browser | `1280 x 900`; root/body `1265 / 1265`; corrected/original/revenue/later routes verified |
| Mobile browser | `390 x 844`; root/body `375 / 375`; no page-level horizontal overflow |
| Browser console warnings/errors | None |
| Full Compose | Rebuilt Web/API/Worker/Elasticsearch; all six services healthy/running |

Known M19 boundaries:

- the source boundary is one company, one report period, three filings, and
  five audited fields;
- `CorrectionItem` is a manually reviewed core-field annotation, not arbitrary
  financial-table extraction;
- document-level supersession and conflict are deterministic policy fixtures,
  not additional real-source chains;
- the Answer Provider remains `deterministic-offline-template-v1`, and the
  correction query does not call an answer LLM;
- 12/12 bounded Cases do not establish final-test or production quality;
- selective multimodal Evidence, final corpus scale, security/performance
  approval, and document operations remain M20-M23.

## M20 Selective Multimodal Evidence

| Capability | Status | Evidence |
|---|---|---|
| Text-first trigger | ✅ | Explicit chart/table, scanned/low-text, insufficient-text, and incomplete-structure reasons; text-only returns zero calls |
| One-page/one-call boundary | ✅ | PDF 23 only; maximum one Provider call per query |
| Independent visual identity | ✅ | Source SHA-256 → DocumentIR SHA-256 → Renderer fingerprint → Artifact ID → PNG SHA-256 |
| Immutable visual storage | ✅ | Page/chart/table PNGs stored in local and MinIO content-addressed keys; bytes and Hashes match |
| Targeted renderer | ✅ | PyMuPDF loads only page index 22, validates page/BBox/version drift, and produces deterministic full-page/Clip dimensions |
| Chart Evidence | ✅ | Real Apple 2024 10-K chart PNG, title, series, nearby text, source entry, and server-owned BBox |
| Table Evidence | ✅ | Structured React table plus immutable table Artifact, headers, unit/caption, page, section, and BBox |
| Numeric validation | ✅ | September 2024 values 430/210/322 map to exact row 1/2/3 and column 6 Cells |
| Fallback and abstention | ✅ | Text-only uses `0/0`; visual prediction failure preserves text/PDF and historical source-table context while `inspection.numericValues` remains empty |
| Provider boundary | ✅ | Adapter-backed `deterministic-offline-visual-acceptance-v1`; `real_vlm_enabled=false`, `model_called=false` |
| API and Range | ✅ | Query, Artifact content, and Eval foundation endpoints; PNG/PDF single Range returned `206` |
| Frontend workbench | ✅ | Trigger rail, chart, Cell ledger, table, text Evidence, PDF.js BBox, loading/error/failure states, and URL restoration |
| Frozen Eval | ✅ | 12/12 Cases; all trigger/page/BBox/numeric/fallback/identity/call-limit metrics `1.0` |
| AC-04 | ✅ | Human-readable acceptance in `docs/eval/M20-selective-multimodal-evidence.md` |
| Full quality gates | ✅ | 16 frontend files / 63 tests; 321 Python tests; Ruff/Pyright/build; M7/M9-M20 Validators |
| Contract stability | ✅ | OpenAPI and generated TypeScript byte-stable after consecutive regeneration |
| Production approval | ⬜ | One reviewed Apple page and deterministic adversarial variants do not satisfy final scale or real-VLM approval |

## M20 verification snapshot

Verified locally on 2026-08-05:

| Check | Result |
|---|---|
| `pnpm lint` / `typecheck` / `build` | Passed; Vite emitted only the existing large-chunk advisory |
| `pnpm test` | 16 files / 63 tests passed |
| `uv run ruff check .` | Passed |
| `uv run pyright` | 0 errors |
| `uv run pytest` | 321 tests passed; one known TestClient deprecation warning |
| Artifact builder | ArtifactSet `48fe8078…a988af`; repeat build returned three `created=false` results |
| Eval builder | Dataset `6751bb33…dc7f0`; Report `e848dc89…49002f`; 12/12 passed |
| M20 Validator | `M20_SELECTIVE_MULTIMODAL_EVIDENCE_VALID`; local/MinIO PNG equality and PDF/PNG Range `206` |
| Frozen Validators | M7, M9-M15, M17-M20 all passed; upstream identities and decisions unchanged |
| OpenAPI / TypeScript | Consecutive generation byte-stable |
| Chart browser route | `VERIFIED`; PDF 23; `1/1` calls; 430/210/322 Cell matches |
| Text-only browser route | `TEXT_ONLY`; `0/0` calls; no visual numbers |
| Visual-failure browser route | `FAILED`; text/PDF and labelled historical table retained; no validated answer values |
| Responsive browser | Desktop and 390 × 844 passed with no page-level overflow |
| Browser console warnings/errors | None |
| Compose | Web/API/Worker/PostgreSQL/Elasticsearch/MinIO running and required services healthy |

Known M20 boundaries:

- the real-source acceptance boundary is one Apple filing page;
- chart/table Cells and regions are reviewed fixture annotations, not arbitrary
  automatic visual extraction;
- scanned-page and tampered-value Cases are deterministic adversarial variants;
- the real VLM and answer model remain disabled;
- 12/12 bounded Cases do not establish final-test or production quality;
- final corpus scale, unified security/performance approval, and document
  operations remain M21-M23.

## M21 Final Corpus and Isolated Split

| Capability | Status | Evidence |
|---|---|---|
| Final source scope | ✅ | 11 companies, 3 industries, 123 documents, 31 event chains |
| Split isolation | ✅ | company/event-chain-owned development, held-out, final-test, adversarial splits |
| Source/viewer identity | ✅ | official SEC HTML or accepted PDF bytes plus independent viewer projection hashes |
| DocumentIR/ChunkSet | ✅ | 21,160 Parents and 58,269 Children; every document bound to parser/chunk identities |
| Market evidence | ✅ | 35 deterministic calculations, 10 equities, XLK/XLF/XLP, 13 raw snapshots |
| Final Dataset | ✅ | 200 stable-Evidence Cases, six categories, 20 Smoke and 20 sealed final Cases |
| Evidence-label quality gate | ✅ | 113 defective heading/contents anchors replaced from frozen IR/Chunks; minimum selector score 277; exact Child coverage required |
| Question/Evidence alignment | ✅ | fact-specific questions; temporal first/last labels; Agent and visual intent made explicit |
| Leakage boundary | ✅ | final IDs excluded from Smoke/model/threshold/ablation inputs |
| Selected-Qwen vector caches | ✅ | 123 document artifacts cover 58,269 Children; cache identity and vectors revalidated |
| Final embedding Manifest | ✅ | `qwen_embedding_final_corpus_v1`; fingerprint `41ae4822…e0de` |
| Final Elasticsearch index/Alias | ✅ | `alphalens_final_v003_e8e8fb37302f`; Alias `alphalens_final_corpus_current` |
| Foundation API/UI | ✅ | Admin-authenticated corpus/evaluation APIs report `FINAL_CORPUS_READY` / `FINAL_EVALUATION_DATA_READY` |
| M21 Validator | ✅ | `M21_FINAL_FOUNDATION_VALID`; live Alias, 58,269 count, API identity and frozen foundations verified |
| Production approval | ⬜ | explicitly false |

Current immutable M21 identities:

- corpus: `e435e075862434961b18221f52dd873faf1e9158e839cd561e293d3d0178ea5f`;
- market: `e426602df2644ab31f975ab991cfe1e333d0f6d171b8176ef4e4c25ae0692f5e`;
- Dataset: `61c392d7b16d585ae9c162967cc20abcccc127bde312f1747c682933d5133a16`;
- sealed holdback: `6d4f1cd7c1f637397cc3ea45952cd7208d5f7c4aaabd0f44389227210eeed71c`.

Known M21 boundaries:

- SEC HTML PDF projections are viewer/parser artifacts, not official SEC PDFs;
- generated Case expansion is source-verified but not entirely manually labelled;
- final labels are frozen but do not become a quality approval until M22;
- runtime Agent network access, real Answer Model, real VLM, and production
  approval remain disabled.

## M22 Unified Eval, Security, Performance, and Observability

| Capability | Status | Evidence |
|---|---|---|
| Unified report contract | ✅ | binds corpus/Dataset/market/embedding/index/retrieval/reranker/answer/correction/Agent/multimodal identities |
| Four split/category view | ✅ | protected `/eval` UI and API contracts |
| Retrieval final runner | ✅ | Smoke, acceptance and explicit one-time final scopes implemented |
| Metadata-scoped query plans | ✅ | exact filing filter, fixed `zh-en-finance-v1` expansion, balanced temporal endpoints; no Gold quote/answer injection |
| Final lane fusion policy | ✅ | metadata-profiled RRF: single `4:1`, temporal `1.5:1`, correction `1:1`; profile derives from plan/event metadata; reranker disabled |
| Frozen retrieval quality gate | ✅ | report-level gate passed for clean Smoke, Acceptance, and one-time Final |
| Threshold/final isolation | ✅ | final execution requires clean Git and `--thresholds-frozen-before-final` |
| Seven ablations | ✅ | retrieval, reranker, context, chunking, embedding, answer, multimodal routing |
| Bad Case workflow | ✅ | expected/actual Evidence, filters, PostgreSQL notes, row versions and CSRF |
| Performance/recovery runner | ✅ | seven latency measurements and seven recovery probes with local machine identity |
| Security runner | ✅ | 14 Guest/CSRF/request/rate/prompt/tool/path/Citation/HTML/log cases |
| Protected Eval UI | ✅ | Guest gate, Admin session, quality rails, latency, security and non-claim boundary |
| Final retrieval reports | ✅ | Acceptance Run `97b7d479…3f61c`; Final Run `80c3e59f…234ea`; read-only validator passed |
| Sealed final holdback | ✅ | executed exactly once after committed thresholds; 15 eligible final Cases; final-test Recall@10 `0.966667` |
| Unified/performance/security reports | ✅ | Unified Run `2d6a1769…f55ca`; 200 Cases, seven latency/recovery ledgers, 14 security Cases |
| M22 Validator | ✅ | `M22_UNIFIED_ACCEPTANCE_VALID`; protected API and PostgreSQL note round-trip verified |
| Production approval boundary | ✅ | explicitly remains false; no SLA, Answer LLM, real VLM, or paid-model claim |

M22 implementation preflight on 2026-08-06:

- six final-foundation/Unified-Eval/Operations frontend files: 16 tests passed;
- M21-M23 concentrated Python suite: 72 tests passed;
- Ruff and repository Pyright: passed;
- OpenAPI and generated TypeScript: byte-stable across consecutive generations;
- these checks prove implementation consistency, not final quality/security/
  performance acceptance.

M21 final acceptance on 2026-08-08:

- 123 selected-Qwen vector artifacts and 58,269 vectors verified;
- embedding Manifest fingerprint `41ae4822…e0de`;
- index report fingerprint `c7dbb25c…9f25`;
- index identity `e8e8fb37…5bab` and physical index
  `alphalens_final_v003_e8e8fb37302f`;
- live Alias `alphalens_final_corpus_current` verified against Elasticsearch
  8.19.0 with SmartCN;
- M21 Validator passed after verifying Guest denial and an authenticated local
  Admin read of the protected foundation APIs.

M21 Evidence-label remediation on 2026-08-08:

- the first M22 Acceptance report was rejected because heading/contents Blocks
  had been labelled as factual repurchase Evidence;
- 113 of 120 repurchase anchors were deterministically replaced from frozen
  DocumentIR and Child-covered source spans; minimum quality score `277`;
- no source, viewer, parser, ChunkSet, vector, model, or indexed Child content
  changed;
- Corpus, Market, Dataset, Holdback, Embedding Manifest, Index Report, and
  physical-index identities were re-frozen before final-test execution;
- the sealed final holdback remains unexecuted; see ADR-0025.

M21 question/query-plan alignment on 2026-08-08:

- single-document, Agent, hard-negative, multimodal, and temporal questions now
  ask for the same fact represented by required Block-level Evidence;
- temporal labels and expected claims both bind only the first and last event-
  chain endpoints;
- non-temporal retrieval resolves one exact filing document; temporal retrieval
  runs two endpoint-filtered queries and balances them before lane fusion;
- Chinese questions receive the frozen `zh-en-finance-v1` repurchase,
  correction, or visual expansion without injecting answers or Evidence text;
- Dataset `61c392d7…33a16`, sealed holdback `6d4f1cd7…ed71c`, and retrieval
  Config `bb5989d0…d52e92` were re-frozen;
- `M21_FINAL_FOUNDATION_VALID` passed again against the rebuilt API/Worker and
  unchanged `alphalens_final_corpus_current` Alias; see ADR-0026.

M22 development Smoke policy selection on 2026-08-08:

- 17 eligible development Cases ran with no final-test execution, Gold-query
  leakage, or document-filter mismatch;
- BM25 Recall@10 was `1.000000`, Dense `0.764706`, and equal-weight RRF
  `0.941176` because one Chinese Apple temporal Case fell to rank 12/14;
- offline weight sensitivity over the same frozen rankings selected the minimum
  tested BM25:Dense ratio `1.5:1.0` that restored Smoke Recall@10 `1.000000`;
- this provisional `1.5:1.0` ratio used only Smoke; the later rejected
  Acceptance diagnostic informed the metadata profiles below, while final-test
  Cases remained sealed.

M22 first non-final Acceptance diagnostic on 2026-08-08:

- 144 eligible development/held-out/adversarial Cases ran with zero final-
  holdback overlap, no Gold-query leakage, and no document-filter mismatch;
- the provisional global `1.5:1.0` fusion reached overall Recall@10 `0.930556`
  and held-out `0.982759`, but created five fusion zero-hits on correction
  tables and displaced several exact BM25 hits;
- the run was rejected as diagnostic and moved under `.tmp`; it is not a
  quality result or threshold evidence;
- a bounded comparison over the same non-final rankings selected metadata-
  profiled fusion: single-document `4:1`, temporal `1.5:1`, correction `1:1`;
- the policy must now pass a fresh clean-commit Smoke and Acceptance before any
  threshold freeze or final execution.

M22 pre-final threshold selection on 2026-08-08:

- a fresh metadata-profiled non-final observation reached overall Recall@10
  `0.951389`, held-out `0.982759`, Chinese `0.970588`, temporal `0.833333`,
  adversarial/correction `0.538462`, with zero RRF zero-hits and zero Hard-
  Negative outranks;
- frozen floors were rounded down with margin: Smoke `1.00`, Acceptance `0.90`,
  held-out `0.95`, adversarial `0.50`, Chinese `0.90`, temporal `0.80`,
  correction `0.50`, and final-test `0.90`;
- RRF must also remain at least the best single lane overall and on held-out
  Cases;
- the threshold-selection report was moved under `.tmp`; the committed Config
  and report-level quality-gate contract must be reproduced from a clean commit
  before the final holdback can be opened.

M22 accepted retrieval and one-time Final on 2026-08-08:

- clean committed Smoke and 144-Case Acceptance both reported
  `quality_gate_passed=true`;
- Acceptance RRF Recall@10: overall `0.951389`, held-out `0.982759`, Chinese
  `0.970588`, temporal `0.833333`, adversarial/correction `0.538462`;
- the sealed final command executed once at Git `d5f423e5…dab6a` with Config
  `bb5989d0…d52e92` and produced Run `80c3e59f…234ea`;
- all 15 eligible final-test Cases were covered atomically; final-test RRF
  Recall@10 was `0.966667`, overall `0.952830`, with zero RRF Zero-Hit Cases
  and zero Hard-Negative outranks;
- no Case ID, Gold quote, answer value, Block ID, or Child ID entered queries,
  and every hard-filter document set matched required Evidence scope;
- one final-test temporal Case covered one of two endpoints at Top 10 and is
  retained as a real Bad Case rather than hidden;
- `scripts/validate_m22_final_retrieval.py` returned
  `M22_FINAL_RETRIEVAL_VALID`; see `docs/eval/M22-final-retrieval.md`.

M22 Unified/Performance/Security acceptance on 2026-08-08:

- frozen Retrieval reports retain execution Git `d5f423e5…dab6a`; Unified,
  Performance, and Security share clean release Git `afa366ef…1c0e5` and bind
  Retrieval by canonical report fingerprints under ADR-0027;
- Unified Run `2d6a1769…f55ca` covers all 200 Cases: 190 PASS, 10 retained Bad
  Cases, overall pass rate `0.950000`, full-recall retrieval Case rate and
  Citation alignment `0.937107`;
- split pass rates are development `0.991667`, held-out `0.975000`, final-test
  `0.950000`, and adversarial `0.650000`; the known final temporal `0.5` recall
  Case remains visible;
- seven measured local latency operations and seven recovery probes passed;
  hybrid retrieval P95 was `4255.665 ms`, and no production SLA is claimed;
- all 14 security Cases passed, including Guest/Admin, CSRF, request/rate,
  prompt/tool/path/Citation, non-executable HTML, and log-redaction boundaries;
- the live protected API returned Guest `403`, Admin-ready Unified,
  Performance and Security states, and a PostgreSQL Bad Case note round-trip;
- `scripts/validate_m22_unified_acceptance.py` returned
  `M22_UNIFIED_ACCEPTANCE_VALID`; see
  `docs/eval/M22-unified-acceptance.md`.

## M23 Product Operations and Final Delivery

| Capability | Status | Evidence |
|---|---|---|
| Document inventory | ✅ | live protected API returns exactly 123 Manifest-derived rows with bounded search/filter |
| Artifact ledger | ✅ | Source, Viewer, IR, ChunkSet, Embedding and Index identities resolve independently; selected document reports `completePipelineVerified=true` |
| Ingestion projection | ✅ | uploaded/parsing/cleaning/chunking/embedding/indexed/failed derived from artifacts rather than a mutable UI flag |
| PostgreSQL operation history | ✅ | action/status/stage/time/Trace/failure/row-version/idempotency persisted |
| Typed API actions | ✅ | verify, reparse, rechunk, reembed, reindex and blocked delete |
| Arbitrary-field rejection | ✅ | extra command/path/SQL/Python/URL/model fields return `422` |
| Fixed CLI executor | ✅ | enum dispatch to repository-owned Python services; no stored command evaluation |
| Reparse/rechunk integration | ✅ | accepted 29-page Apple document reproduced frozen IR and ChunkSet |
| Reembed/reindex path | ✅ | complete selected-Qwen Manifest and immutable index/Alias published and verified |
| Protected Operations UI | ✅ | Guest `403`, Admin session, CSRF `403` without token, inventory/rail/actions/history |
| Delivery documents | ✅ | architecture, setup, demo, verified highlights, technical design Q&A, capability ledger and complete acceptance matrix |
| Operations live report | ✅ | `M23_DOCUMENT_OPERATIONS_ACCEPTED`; 6 actions; fingerprint `8d68b31a…a02` |
| Empty-volume Compose report | ✅ | `M23_EMPTY_COMPOSE_ACCEPTED`; migration `EXITED_0`; API/Worker restart; terminal Task `PARTIAL` |
| Browser report | ✅ | 7 routes × desktop/390px = 14 observations; zero overflow/errors; API connected |
| OpenAPI contract stability | ✅ | JSON `08486b7d…c8db`; TypeScript `e3122957…efb6`; double-generation byte-stable |
| M23 Validator | ✅ | `M23_FINAL_DELIVERY_VALID` against live API, reports, contracts, Compose and delivery files |
| Production approval boundary | ✅ | explicitly remains false |

M23 final acceptance on 2026-08-08:

- M23 Operations, empty-volume Compose, and browser reports share release-
  execution Git `4466c66a…715` under ADR-0028;
- the Operations report covers `VERIFY_PIPELINE`, `REPARSE`, `RECHUNK`,
  `REEMBED`, `REINDEX`, and the expected blocked `DELETE` action;
- every action passed its idempotency check, arbitrary execution remained false,
  runtime network access remained false, and no immutable source was deleted;
- Final vectors were resolved across both reused legacy caches and the final-
  corpus cache by document/runtime/ChunkSet/vector SHA, fixing a real false
  “embedding missing” Operations defect;
- the isolated Compose project used separate ports/volumes, migrated from empty,
  survived API/Worker restart, and retained its durable Task;
- real browser observations covered `/research`, a durable `/tasks/{id}` route,
  `/corrections`, `/multimodal`, `/foundation`, `/eval`, and `/operations` at
  `1280 × 900` and `390 × 844`;
- `scripts/validate_m23_final_delivery.py` returned
  `M23_FINAL_DELIVERY_VALID` with 123 documents, 200 Cases, six accepted
  operation records, 14 browser observations, byte-stable contracts and valid
  Compose configuration.

Canonical M23 identities:

- Operations fingerprint:
  `8d68b31a8737caacc700fd92ff7160060736ce6a135b6696999c90ad7c691a02`;
- Empty Compose report SHA-256:
  `2dc26b8e075ef82e0b8c24aa6e0381f7e9ac8327db8d0048398bb1108e422915`;
- Browser report SHA-256:
  `beb5bcfebbafaa0922dd7057a6fb27dcfd41a149e6723f608f6267f2a2ca0bd1`.

Known M23 and final-project boundaries:

- the Admin session is local development access, not enterprise IAM;
- the explicit CLI is not a distributed workflow scheduler;
- reembed/reindex preserve complete frozen identities and do not approve a new
  parser/model/index policy;
- final-corpus source deletion is intentionally blocked;
- real Answer LLM, real VLM, rejected rerankers, arbitrary tools and runtime
  Agent network access remain disabled;
- local Hybrid Retrieval P95 `4255.665 ms` exceeds the initial PRD `800 ms`
  target and remains a disclosed optimization gap;
- local Compose/browser/performance evidence is not a production SLA.

## M24 Bilingual Product Clarity

| Capability | Status | Evidence |
|---|---|---|
| Shared workspace shell | ✅ | nested Router layout, desktop sidebar, mobile navigation, route context bar |
| Question-first research entry | ✅ | concise product thesis and visible quick-start focus action |
| Research mode separation | ✅ | Guided Research, Retrieval Lab, and Evidence Audit tabs |
| Progressive research scope | ✅ | collapsed scope summary plus typed core/advanced controls |
| Progressive task history | ✅ | recent tasks and retries remain collapsed until requested |
| Chinese/English presentation | ✅ | persistent LocaleProvider and bilingual route/research copy |
| Localized sample questions | ✅ | selected sample follows locale; manual query remains unchanged |
| Accessibility relationships | ✅ | tablist/tab/tabpanel controls and semantic details/summary disclosures |
| Desktop acceptance | ✅ | `1440 × 900`; primary research CTA visible; no horizontal overflow |
| Mobile acceptance | ✅ | `390 × 844`; quick-start visible and focuses `#agent-query`; no overflow |
| Browser console | ✅ | no errors observed across locale, mode, and scope interactions |
| Dependency boundary | ✅ | no new production dependency, API schema, corpus, model, or index change |

M24 verification on 2026-08-09:

- targeted frontend regression: 4 files / 22 tests passed;
- full frontend suite: 23 files / 81 tests passed;
- frontend lint, TypeScript, and Vite production build passed; 709 modules
  transformed with the existing non-blocking large-chunk advisory;
- Ruff passed; Pyright reported 0 errors / 0 warnings; Pytest passed all 407
  tests with the retained third-party Starlette TestClient deprecation warning;
- `docker compose config --quiet` passed;
- English desktop rendered the English default sample question with zero
  unintended visible Han text;
- all three Research tabs reached `aria-selected=true` during browser checks;
- expanding Research Scope exposed the existing Company control;
- accepted design and browser evidence are recorded in
  `docs/plans/M24-bilingual-product-clarity.md`,
  `docs/eval/M24-bilingual-ui.md`, and ADR-0029;
- M24 did not rerun or mutate the sealed M22 Final Holdback or accepted M23
  reports.

## Final completion state

AlphaLens is complete within the frozen public-data/local-prototype boundary.
The accepted M23 evidence remains immutable, and the current working tree adds
the verified M24 product-clarity and M25 security/quality layers.

M25 repository gate snapshot on 2026-08-10:

| Gate | Result |
|---|---|
| `pnpm lint` | PASS |
| `pnpm typecheck` | PASS |
| `pnpm test` | 23 files / 82 tests PASS |
| `pnpm build` | PASS; 709 modules transformed |
| `uv run ruff check .` | PASS |
| `uv run pyright` | 0 errors / 0 warnings |
| `uv run pytest` | 409 tests PASS; one retained third-party warning |
| `docker compose config --quiet` | PASS |
| `pnpm audit --prod --audit-level moderate` | PASS; no known vulnerabilities |
| `git diff --check` | PASS |

M24 repository gate snapshot on 2026-08-09:

| Gate | Result |
|---|---|
| `pnpm lint` | PASS |
| `pnpm typecheck` | PASS |
| `pnpm test` | 23 files / 81 tests PASS |
| `pnpm build` | PASS; 709 modules transformed |
| `uv run ruff check .` | PASS |
| `uv run pyright` | 0 errors / 0 warnings |
| `uv run pytest` | 407 tests PASS |
| `docker compose config --quiet` | PASS |

Final repository gate snapshot on 2026-08-08:

| Gate | Result |
|---|---|
| `pnpm lint` | PASS |
| `pnpm typecheck` | PASS |
| `pnpm test` | 22 files / 79 tests PASS |
| `pnpm build` | PASS; 706 modules transformed |
| `uv run ruff check .` | PASS |
| `uv run pyright` | 0 errors / 0 warnings |
| `uv run pytest` | 407 tests PASS |
| `docker compose config --quiet` | PASS |
| M21/M22/M23 read-only Validators | PASS |
| OpenAPI/TypeScript double generation | BYTE_STABLE |

Non-blocking maintenance observations retained from the gate output:

- Vite route splitting is active. The ECharts renderer chunk remains
  `511.07 kB`, slightly above the default `500 kB` warning threshold, and the
  PDF.js module Worker is a separate `1,312.45 kB` static asset; neither is a
  hidden build failure;
- Pytest reports one third-party Starlette `TestClient` deprecation warning;
  there are no failing tests or type/lint warnings in project code.

Final immutable policy:

```text
DO NOT rerun the sealed M22 Final Holdback.
production_approved=false
production_sla_claimed=false
reranker_enabled=false
real_answer_model_executed=false
real_vlm_executed=false
runtime_agent_network_access=false
```

The Git revision containing these reports and documents is the evidence-
publication commit. Accepted M22/M23 reports intentionally retain the earlier
Git revisions that actually executed their gates; repository history and
canonical report fingerprints connect the stages without a self-referential SHA
inside this file.
