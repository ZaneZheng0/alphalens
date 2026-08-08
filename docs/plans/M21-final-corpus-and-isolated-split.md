# M21 Final Corpus and Isolated Split

- Status: In progress
- Started: 2026-08-05
- Parent roadmap: `docs/plans/PROJECT-COMPLETION-ROADMAP.md`
- Frozen upstream baseline: M20 commit `97a4bbc`

## Objective

Expand the accepted AlphaLens vertical slices to the PRD final data boundary
without weakening any M7-M20 identity or silently tuning on the final set:

~~~text
10 SEC companies + 1 correction company
→ 123 immutable source documents
→ 31 company/event-isolated chains
→ 35 frozen market calculations
→ 200 stable-Evidence Cases
→ development / held-out / final / adversarial isolation
→ selected-Qwen vectors and an independent Elasticsearch Alias
~~~

## Frozen scope

- companies: AAPL, MSFT, JPM, WMT, KO, NVDA, GS, COST, GOOGL, BAC,
  plus TransUnion as the adversarial correction chain;
- industries and benchmarks:
  - technology / XLK;
  - financials / XLF;
  - consumer / XLP;
- filing period: report dates from 2022-01-01 through 2025-12-31, with a
  filing cutoff of 2026-06-30;
- document composition:
  - 110 official SEC Inline XBRL HTML filings;
  - 10 previously accepted official Apple/NVIDIA PDFs;
  - 3 previously accepted TransUnion correction PDFs;
- split ownership:
  - development: 5 companies / 60 documents / 15 chains / 120 Cases;
  - held-out: 3 companies / 36 documents / 9 chains / 40 Cases;
  - final holdback: 2 companies / 24 documents / 6 chains / 20 Cases;
  - adversarial: 1 company / 3 documents / 1 chain / 20 Cases.

## Source and projection decision

Official SEC Inline XBRL HTML remains the source truth. AlphaLens preserves its
exact bytes and builds a deterministic PyMuPDF PDF projection only for the
existing PDF.js viewer, page coordinates, DocumentIR, and Parent-Child pipeline.
The projection is labelled as a viewer artifact and never represented as the
official filing PDF.

Acquisition is an explicit networked build. Runtime Agent execution remains
network-disabled, and offline verification never silently reacquires a source.

## Data and evaluation identities

- canonical Corpus Manifest binds every source, viewer PDF, DocumentIR,
  ChunkSet, stable Evidence anchor, company, split, and event chain;
- market artifacts preserve allowlisted provider responses, normalized XNYS
  sessions, deterministic 5/10/20-session calculations, and runtime-network
  disabled labels;
- the 200-Case Dataset uses source-owned Block/page/quote identities rather
  than Chunk IDs;
- repurchase Evidence selection requires a substantive fact, exact source
  quote, and complete Child coverage; headings, contents entries, cross-
  references, and non-equity repurchase homonyms are rejected;
- final-test Cases are excluded from Smoke IDs and all threshold/model
  selection inputs;
- the selected M8 Qwen runtime is reused without changing the M8 selection
  report, then published under `alphalens_final_corpus_current` rather than the
  historical M9 Alias.
- ten unchanged Apple/NVIDIA ChunkSets reuse their already verified M8 Qwen
  vector caches only after candidate, runtime, ChunkSet, ordered Child IDs,
  dimensions, normalization, and file hashes all match; the other 113
  documents receive new final-corpus caches.

## Acceptance

1. corpus validation proves 11 companies, 3 industries, 123 documents,
   31 event chains, and company/event-chain isolation;
2. every SEC source, viewer PDF, DocumentIR, ChunkSet, and stable Evidence
   anchor is byte- and identity-verified locally;
3. market validation proves 35 calculations, 10 equities, XLK/XLF/XLP, 13 raw
   provider snapshots, and no runtime network access;
4. Dataset validation proves exactly 200 Cases, six capability categories,
   20 Smoke Cases, 20 sealed final Cases, hard negatives, security attacks, and
   no company/event-chain leakage;
5. selected-Qwen vector artifacts cover every one of the 58,269 final Children;
6. Elasticsearch Mapping `_meta`, count, complete Child IDs, exact-ID smoke,
   physical index, and Alias all match the immutable Report;
7. the API exposes corpus and evaluation ledgers only after all artifacts and
   live Elasticsearch state agree;
8. the frontend renders loading, failure, split-seal, source, index, market,
   dataset, and non-production boundaries at desktop and mobile widths;
9. all frozen upstream validators and repository quality gates remain green.

The first M22 Acceptance run exposed a heading-label defect before the final
holdback was opened. ADR-0025 records the explicit repair and downstream
identity re-freeze; the rejected run remains diagnostic-only.

A subsequent Smoke diagnostic exposed question/Evidence and query-scope
misalignment without opening the final holdback. ADR-0026 records the aligned
fact questions, endpoint-only temporal labels, exact filing filters, fixed
Chinese-to-English expansion, and balanced two-endpoint query policy. The
Corpus, vectors, physical index, and Alias remain unchanged; Dataset and
holdback identities below are the re-frozen versions.

## Verification

~~~powershell
uv run python scripts/build_m21_final_corpus.py
uv run python scripts/build_m21_final_market.py
uv run python scripts/build_m21_final_dataset.py
uv run python scripts/build_m21_final_index.py
uv run python scripts/validate_m21_final_foundation.py

pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest
docker compose config --quiet
~~~

## Current immutable evidence

- Corpus fingerprint:
  `e435e075862434961b18221f52dd873faf1e9158e839cd561e293d3d0178ea5f`;
- Dataset fingerprint:
  `61c392d7b16d585ae9c162967cc20abcccc127bde312f1747c682933d5133a16`;
- final holdback fingerprint:
  `6d4f1cd7c1f637397cc3ea45952cd7208d5f7c4aaabd0f44389227210eeed71c`;
- market fingerprint:
  `e426602df2644ab31f975ab991cfe1e333d0f6d171b8176ef4e4c25ae0692f5e`;
- 21,160 Parents and 58,269 Children;
- Embedding Manifest fingerprint:
  `41ae48221a9177d6510be25aee7b4b151c493bf93ea3d31e00bcfe413416e0de`;
- Index Report fingerprint:
  `c7dbb25c0eccdd057580880f8c600937e94e46411c1df672aa2a7ac1b1039f25`;
- physical index `alphalens_final_v003_e8e8fb37302f` published under the
  `alphalens_final_corpus_current` Alias.

## Explicit non-claims

- deterministic generated Cases are source-verified but are not all manually
  reviewed;
- PyMuPDF projections are viewer artifacts, not official SEC PDFs;
- final-test labels are frozen but not yet an M22 quality approval;
- M21 does not approve a real VLM, answer model, production deployment,
  security posture, or performance SLA.
