# AlphaLens engineering case study

AlphaLens is a local, evidence-first RAG prototype for public-company event
research. It connects filing provenance, temporal versioning, hybrid retrieval,
deterministic market calculations, and citation navigation in one workbench.

## What is implemented

- React, TypeScript, Vite, TanStack Query, Zustand, PDF.js, and ECharts web
  workbench;
- FastAPI/Pydantic API with PostgreSQL-backed task and operation state;
- independent Python Worker for bounded document and task execution;
- PostgreSQL, Elasticsearch, and MinIO/local object storage;
- public filing Manifest/Hash verification, PyMuPDF DocumentIR, and
  structure-aware Parent-Child chunks;
- Qwen3-Embedding-0.6B QInt8 ONNX CPU vectors with BM25, Dense, and
  application-layer RRF retrieval;
- As-Of resolution, field-level corrections, typed read-only market tools,
  deterministic return calculations, and Claim-Level Citation metadata;
- PDF page/BBox navigation, correction comparison, event charts, retrieval
  audit, Eval control room, and typed document operations.

## Verified frozen scope

The accepted final artifacts currently describe:

- 11 public companies across 3 industries;
- 123 immutable documents;
- 31 event chains;
- 58,269 indexed Child units;
- 200 unified evaluation Cases with 10 retained Bad Cases;
- 15 eligible final-test retrieval Cases with RRF Recall@10 `0.966667`.

These values are copied from immutable reports and are not general production
quality claims. Local performance evidence is not a production SLA.

## Frontend engineering focus

The frontend models QueryBundle, Durable Task, Tool Call, SSE Event, Answer,
Citation, Correction, and Market Series as separate state domains. It supports
refresh recovery, idempotent event reduction, task lineage, retry and cancel
flows, server-authoritative citation resolution, and bilingual navigation.

The UI deliberately exposes evidence and capability boundaries instead of
rendering an opaque chat transcript. PDF page numbers, URLs, quotes, and
coordinates come from validated server metadata rather than model-generated
markup.

## Explicit boundaries

- `production_approved=false`;
- no production SLA or high-concurrency claim;
- no real Answer LLM or real VLM execution;
- no GraphRAG, multi-agent orchestration, or arbitrary execution tool;
- committed market snapshots are not real-time market data;
- the project is a local research prototype, not investment advice.

For the detailed trade-offs and evidence map, see
`docs/delivery/TECHNICAL-DESIGN-QA.md` and
`docs/delivery/CAPABILITY-AND-NON-CLAIM-LEDGER.md`.
