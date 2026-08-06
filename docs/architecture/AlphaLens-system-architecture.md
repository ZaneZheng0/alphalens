# AlphaLens system architecture

This document describes the accepted modular-monolith plus independent Worker
architecture. It is a code and runtime map, not a production-scale claim.

## Runtime topology

```mermaid
flowchart LR
    U["Researcher / Admin browser"] --> W["React + TypeScript + Vite"]
    W -->|"REST + replayable SSE"| A["FastAPI modular monolith"]
    A --> P[("PostgreSQL")]
    A --> E[("Elasticsearch")]
    A --> M[("MinIO")]
    A -->|"durable Task + Job"| P
    K["Independent Python Worker"] -->|"lease / heartbeat / events"| P
    K --> E
    K --> M
    D["Explicit local M23 CLI"] -->|"typed operation ID"| P
    D -->|"fixed Python services"| E
    D --> M
```

Deployment is Docker Compose for API, Worker, Web, PostgreSQL, Elasticsearch,
and MinIO. Redis, Kubernetes, microservices, multi-Agent orchestration, and
GraphRAG are outside the accepted scope.

## Ownership boundaries

| Layer | Owns | Must not own |
|---|---|---|
| Web | controls, task state reducer, timeline, charts, PDF.js, Debug/Eval/Admin UX | final calculations, Citation construction, model-generated HTML execution |
| API | schemas, auth/CSRF, task creation, routing, retrieval orchestration, server-owned source mapping | background thread execution, arbitrary command execution |
| Worker | leased jobs, typed tools, retrieval/model adapters, validation, durable events | public HTTP session state, unbounded retries |
| PostgreSQL | Tasks, Jobs, Events, tool calls, market snapshots, Eval notes, operation history | vector search payloads, source binaries |
| Elasticsearch | immutable BM25/Dense documents, metadata filters, physical indexes and Aliases | source of truth for document bytes or labels |
| MinIO/local raw store | immutable sources, viewer PDFs, IR, visual artifacts | mutable business state |
| Local M23 CLI | fixed reparse/rechunk/reembed/reindex services | SQL/Python/shell/path/network supplied by the browser |

## Ingestion and index publication

```mermaid
flowchart TD
    S["Official SEC HTML or accepted official PDF"] --> H["Manifest + SHA-256"]
    H --> V["Viewer PDF artifact"]
    V --> IR["PyMuPDF DocumentIR"]
    IR --> C["Structure-aware Parent / Child ChunkSet"]
    C --> Q["Pinned Qwen ONNX CPU embeddings"]
    Q --> VM["123-document vector Manifest"]
    C --> IDX["Immutable Elasticsearch physical index"]
    VM --> IDX
    IDX --> AL["Atomic Alias: alphalens_final_corpus_current"]
    H --> EV["Stable Evidence anchors"]
    IR --> EV
    C --> EV
```

Official SEC Inline XBRL HTML remains the source identity. Its deterministic PDF
projection is labelled as a viewer/parser artifact and is never described as an
official SEC PDF.

## Research task sequence

```mermaid
sequenceDiagram
    participant UI as React Workbench
    participant API as FastAPI
    participant PG as PostgreSQL
    participant WK as Worker
    participant ES as Elasticsearch
    participant VAL as Validators

    UI->>API: POST typed query + structured controls
    API->>PG: create Task, Job and initial Event atomically
    API-->>UI: Task snapshot + Trace ID
    WK->>PG: claim with lease / SKIP LOCKED
    WK->>WK: route + As-Of scope
    WK->>ES: BM25 and Dense lanes
    WK->>WK: application RRF + ContextPack
    WK->>PG: durable retrieval/tool events
    WK->>WK: read-only market query + deterministic calculation when routed
    WK->>VAL: Citation, numeric and temporal validation
    VAL-->>WK: pass or fail-closed result
    WK->>PG: atomic final answer event and Job terminal state
    UI->>API: SSE with Last-Event-ID / cursor
    API-->>UI: ordered replay then live events
```

The event stream exposes public state, typed tool input/output summaries,
timings, retries, and failures. It does not expose hidden model reasoning.

## Retrieval pipeline

```mermaid
flowchart LR
    Q["Question + QueryBundle"] --> R["Deterministic router"]
    R --> T["As-Of / current / prior scope"]
    T --> F["Metadata hard filter"]
    F --> B["SmartCN BM25 Top-K"]
    F --> D["Qwen Dense Top-K"]
    B --> X["Application-layer RRF"]
    D --> X
    X --> G["Optional frozen reranker audit"]
    G -->|"no candidate passed"| X
    X --> P["Parent + neighbor expansion"]
    P --> CP["Evidence-grouped ContextPack"]
```

The rejected rerankers remain visible as ablations but are not enabled in the
accepted product path.

## Citation authority

```mermaid
flowchart TD
    CP["Allowlisted Evidence IDs"] --> AP["Answer Provider adapter"]
    AP --> RA["Structured ResearchAnswer"]
    RA --> CV["Citation ID validator"]
    RA --> NV["Numeric validator"]
    RA --> TV["Temporal validator"]
    CV --> SR["Server source resolver"]
    NV --> SR
    TV --> SR
    SR --> C["Document / calculation Citation"]
    C --> UI["PDF.js page + normalized BBox / calculation ledger"]
```

The provider cannot author URLs, page numbers, BBoxes, quotes, dates, or
calculation identities. It may reference only allowlisted IDs; the server maps
those IDs to immutable source records after validation.

## Correction-aware temporal resolution

```mermaid
flowchart LR
    O["Original Filing"] -->|"CORRECTS field scope"| A["Amendment"]
    A -->|"SUPPLEMENTS / confirms"| L["Later Filing"]
    AS["As-Of timestamp"] --> AV["Availability filter"]
    O --> AV
    A --> AV
    L --> AV
    AV --> FR["Field-level resolver"]
    FR --> OUT["reported / corrected / adopted value + Evidence"]
    FR -->|"ambiguous conflict"| STOP["fail closed; no silent merge"]
```

Document availability and field validity are separate. A correction does not
silently replace unrelated fields from the original filing.

## Selective multimodal path

```mermaid
flowchart TD
    Q["Evidence question"] --> TXT["Text-first retrieval"]
    TXT --> G{"Does one chart/table page add evidence?"}
    G -->|"No"| ZERO["0 visual calls"]
    G -->|"Yes"| PAGE["Render one accepted page / target region"]
    PAGE --> AD["Optional VLM adapter; one bounded call"]
    AD --> CELL["Map every numeric value to accepted table Cell"]
    CELL --> PASS{"Exact validation passes?"}
    PASS -->|"Yes"| CARD["Chart / table Evidence card"]
    PASS -->|"No"| FALL["Text/PDF fallback; no unverified number"]
```

The deterministic offline provider is acceptance infrastructure. It is not
presented as a real VLM quality result.

## Document operations sequence

```mermaid
sequenceDiagram
    participant ADM as Admin Web
    participant API as Operations API
    participant PG as PostgreSQL
    participant CLI as Explicit local CLI
    participant SVC as Fixed Python service

    ADM->>API: enum action + CSRF + Idempotency-Key
    API->>API: reject extra fields and non-Admin requests
    alt VERIFY_PIPELINE
        API->>SVC: bounded hash and identity checks
        API->>PG: COMPLETED or FAILED
    else REPARSE / RECHUNK / REEMBED / REINDEX
        API->>PG: QUEUED operation record
        CLI->>PG: load operation by ID and row version
        CLI->>SVC: dispatch fixed enum implementation
        SVC-->>CLI: verified immutable fingerprint
        CLI->>PG: COMPLETED or stable FAILED code
    else DELETE
        API->>PG: BLOCKED / immutable_corpus_delete_denied
    end
```

## Failure and recovery model

- Task events are ordered and reducers are idempotent by Task and sequence.
- Worker leases, heartbeats, bounded attempts, and stale-lease recovery provide
  at-least-once execution with idempotent checkpoints.
- API restarts do not own execution and cannot lose durable Task history.
- SSE reconnect uses a durable cursor; duplicate events are ignored and gaps
  trigger snapshot recovery.
- Elasticsearch publication uses immutable physical indexes and atomic Alias
  switching.
- Operation transitions use row versions and idempotency keys.

## Explicit boundaries

- public-data research prototype; no investment advice;
- local single-node Compose; no production SLA or high-concurrency claim;
- local Admin session; no enterprise IAM claim;
- market data is committed deterministic evidence, not a live trading feed;
- real Answer LLM and real VLM remain disabled for final acceptance;
- no arbitrary SQL, Python, shell, browser, path, or runtime network tool;
- no GraphRAG, multi-Agent system, microservices, or Kubernetes.

