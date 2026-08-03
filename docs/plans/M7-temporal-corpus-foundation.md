# M7 Plan: Multi-Document Temporal Corpus Foundation

- Status: Complete
- Date: 2026-08-03
- Branch: `feature/m7-temporal-corpus-foundation`
- Base branch: `feature/m6-gold-retrieval-eval`
- Related PRD sections: 8.1, 11.4, 14.4, 14.5, 18, 27, 29, 33, 46.3

## Objective

Replace the single-document fixture boundary with the first honest multi-document,
multi-company temporal corpus while preserving the M6 non-production model gate:

```text
10 immutable official filing PDFs
→ 2 companies
→ versioned document manifests
→ deterministic acquisition / DocumentIR / Parent-Child batch pipeline
→ explicit CorporateEvent and DocumentRelation graph
→ company- and event-chain-isolated development / held-out partitions
→ stable-evidence retrieval Dataset extension
→ read-only API and frontend corpus audit view
```

M7 creates the corpus and split foundation required before production Embedding or
Reranker selection. It does not install Torch, Transformers, Sentence Transformers,
download model weights, or approve a production retriever.

## Frozen public corpus

### Apple

```text
2023 Form 10-K
2024 Form 10-K
2025 Q1 Form 10-Q
2025 Q2 Form 10-Q
2025 Q3 Form 10-Q
2025 Form 10-K
```

### NVIDIA

```text
FY2025 Q1 Form 10-Q
FY2025 Q2 Form 10-Q
FY2025 Q3 Form 10-Q
FY2025 Form 10-K
```

All sources must:

- be direct HTTPS PDF URLs from Apple Investor Relations or NVIDIA Investor
  Relations' SEC filing delivery host;
- return `200` without redirects;
- return `application/pdf`;
- match committed byte size and SHA-256;
- remain outside Git after acquisition.

## Temporal event chains

The first corpus records two share-repurchase progress chains:

```text
Apple periodic filing
→ later Apple periodic filing
→ later Apple periodic filing

NVIDIA periodic filing
→ later NVIDIA periodic filing
→ later NVIDIA periodic filing
```

M7 uses `PROGRESSES` only where a later filing reports a later state of the same
repurchase program. It does not fabricate `CORRECTS`, `SUPERSEDES`, or field-level
correction semantics without a real source document.

## Split boundary

The corpus freezes document ownership before annotation:

```text
Apple documents  → development
NVIDIA documents → held_out
```

Rules:

- a company cannot cross development and held-out partitions;
- an event chain cannot cross partitions;
- related documents cannot cross partitions;
- held-out labels cannot be used to tune prompts, thresholds, Chunk parameters, or
  retrieval weights;
- an adversarial partition remains deferred until a third isolated company or event
  chain exists.

This is more honest than forcing development, held-out, and adversarial labels from
only two companies.

## Versioned filing Chunk configuration

Do not mutate `parent-child-v1`, because M4–M6 artifacts and fingerprints depend on
its exact bytes.

Create:

```text
parent-child-filings-v2
supported_document_types = ["10-K", "10-Q"]
```

The actual budget and boundary strategy remain unchanged initially so M7 isolates
the document-type expansion from a Chunk-size experiment.

## Temporal domain contracts

Add strict canonical contracts for:

- `TemporalCorpusManifest`;
- `CorpusDocument`;
- `CorporateEvent`;
- `DocumentRelation`;
- relation type;
- corpus split;
- source-manifest and relation validation;
- deterministic corpus fingerprint.

Validation must reject:

- unknown Manifest filenames or Document IDs;
- duplicate documents, events, or relations;
- company mismatches;
- relation self-loops;
- non-chronological `PROGRESSES`;
- cross-split companies, event chains, or related documents;
- event references to documents outside the corpus;
- declared counts that disagree with contents.

## Batch pipeline

Add one bounded CLI that consumes only a committed corpus filename:

```text
load corpus manifest
→ validate source manifests
→ acquire each immutable PDF
→ parse each DocumentIR
→ build each filing ChunkSet with parent-child-filings-v2
→ write canonical per-document outcomes
→ emit deterministic batch summary
```

Requirements:

- no caller-provided arbitrary URLs or paths;
- deterministic manifest order;
- idempotent `STORED` / `ALREADY_PRESENT` outcomes;
- finite retries inherited from the existing downloader;
- explicit failure document and stage;
- no Embedding or Elasticsearch publication in M7;
- local and MinIO storage remain behind existing adapters.

## Gold Dataset extension

After all ten filing artifacts are verified:

- keep the M6 20-case Apple Dataset immutable as a historical smoke artifact;
- author a new multi-document Dataset version;
- reuse stable Block/character Evidence labels;
- add held-out NVIDIA cases without changing development labels;
- preserve company and event-chain isolation;
- keep `production_candidate_selection_eligible = false`;
- keep the committed lexical baseline a pipeline diagnostic, not a production
  quality claim.

## API and frontend

Add one read-only endpoint:

```text
GET /api/v1/corpora/temporal/foundation
```

Expose:

- corpus identity and fingerprint;
- company, document, event, relation, and split counts;
- source verification state;
- per-company temporal chain summaries;
- Parser/Chunk batch completion state;
- explicit `MODEL_SELECTION_NOT_RUN` and `ADVERSARIAL_SPLIT_DEFERRED` boundaries.

The frontend adds a compact temporal-corpus card and timeline to the Evidence Folio.
It must not imply that product Temporal RAG or model selection already exists.

## Failure paths

Tests must cover:

- unsafe or missing corpus filename;
- invalid or non-canonical corpus JSON;
- duplicate document/event/relation identity;
- unknown document Manifest;
- relation self-loop;
- relation company mismatch;
- non-chronological progress relation;
- company or event chain crossing splits;
- acquisition/parse/chunk failure attribution;
- batch rerun idempotency;
- API missing/corrupt corpus or batch report;
- frontend API failure and honest capability disclosure.

## Non-goals

- production Embedding model selection;
- Torch, Transformers, Sentence Transformers, CUDA, or GPU support;
- Dense Retrieval, RRF, Reranker, or product query API;
- field-level correction without a real correction filing;
- adversarial split manufactured from the same two event chains;
- PostgreSQL migration of the complete temporal model;
- Agent, market-data, SSE, generation, or multimodal execution;
- GraphRAG, multi-agent orchestration, or arbitrary execution tools.

## Definition of done

- ten committed manifests resolve to verified immutable official PDFs;
- all ten sources can be acquired, parsed, and chunked idempotently;
- filing ChunkConfig v2 is versioned without invalidating v1;
- temporal corpus bytes and batch report bytes are canonical and reproducible;
- company, event-chain, and relation split isolation fails closed;
- at least one complete share-repurchase progress chain exists per company;
- a new multi-document stable-evidence Dataset contains a real held-out company;
- API and UI expose the exact corpus and non-model boundary;
- all repository checks, real-artifact checks, Docker, and browser verification pass.

## Verified outcome

Verified locally on 2026-08-03:

- ten official PDFs resolved through committed Manifests:
  - Apple: six `development` filings;
  - NVIDIA: four `held_out` filings;
- the corpus contains two source-backed share-repurchase events and eight
  chronological `PROGRESSES` relations;
- all eight relation Evidence Block IDs were found in the declared source
  DocumentIR;
- corpus fingerprint:
  `2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4`;
- `parent-child-filings-v2` fingerprint:
  `6f6a565d1d9685f2f33b2b7bb5c8177ea0b20a542b20105ad0aed0e35bed871e`;
- the bounded batch rerun returned `ALREADY_PRESENT` for all ten source,
  DocumentIR, and ChunkSet stages;
- batch report fingerprint:
  `bc9f07c66edf15a3c350d02e25ee42b1c3cb5dae5e79b531455cfdea28d8007f`;
- the multi-document Dataset contains 16 cases, 21 Required Evidence spans, and
  16 typed Hard Negatives;
- the Dataset split is eight Apple `development` and eight NVIDIA `held_out`
  cases, with 12 English and four Chinese queries;
- Dataset fingerprint:
  `3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d`;
- every Dataset label matches exact DocumentIR text, page, character range, and
  current v2 Child coverage;
- every Hard Negative remains independently rankable from its referenced Evidence;
- company, event-chain, and relation Split isolation fails closed;
- the API returned `200 TEMPORAL_CORPUS_READY` with Corpus, Batch, Dataset, and
  Manifest identities cross-verified;
- the frontend rendered the Temporal Corpus card, Apple/NVIDIA switch, filing
  timeline, Evidence markers, and non-model disclosures;
- desktop, 1280px, and 390px browser checks passed with no horizontal overflow or
  browser console warnings/errors;
- frontend lint, typecheck, four tests, and production build passed;
- Ruff, Pyright, and all 110 Python tests passed;
- OpenAPI/TypeScript regeneration, Docker Compose validation, image rebuild, and
  six-service startup passed.

The implementation still reports:

```text
MODEL_SELECTION_NOT_RUN
ADVERSARIAL_SPLIT_DEFERRED
temporal_rag_available = false
product_retrieval_available = false
```

Draft PR CI run `30792942009` passed Frontend, Python, Contract drift, and Docker
Compose. No model runtime or weight boundary is approved by M7.
