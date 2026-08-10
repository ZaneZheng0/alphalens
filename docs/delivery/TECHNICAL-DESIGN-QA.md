# AlphaLens technical design Q&A

Use this as a reasoning guide, not a memorized script. It was audited against
the accepted M21/M22/M23 evidence on 2026-08-08. Every answer should end at a
file, report, Trace, test, or visible product behavior that the reviewer can
inspect.

## Product and scope

### 1. What problem does AlphaLens solve?

Ordinary document search does not know which Filing was available at a past
date, whether a later amendment corrects one field or the whole document, or how
to combine a disclosure with deterministic market calculations. AlphaLens
turns that into one auditable workflow with As-Of scope, bounded tools,
validated answers, and source-level Citations.

### 2. Why is this not a normal RAG chatbot?

The product has four additional state machines: temporal/version resolution,
durable Agent execution, deterministic calculation, and validation/Citation
resolution. A retrieved paragraph is only one input; it is not automatically a
valid answer.

### 3. Why choose company repurchase research?

Repurchase disclosure appears across 10-K/10-Q filings, has dates and versions,
can be linked to market windows, and contains text, tables, and charts. It is
complex enough to expose real RAG tradeoffs while remaining bounded enough for
a reproducible individual project.

### 4. What is deliberately out of scope?

Investment advice, live trading, arbitrary web research, multi-Agent systems,
GraphRAG, Kubernetes, microservices, enterprise IAM, production SLA, and
unapproved real Answer/Vision models. State the boundary before discussing
future extensions.

## Data and parsing

### 5. How do you guarantee source reproducibility?

Each source is Manifest-owned and SHA-256-bound. Official SEC Inline XBRL HTML
bytes remain the source truth; projected PDFs, DocumentIR, ChunkSets, vectors,
and indexes each have separate immutable identities. Offline validation never
silently reacquires a source.

### 6. Why project SEC HTML to PDF?

The existing viewer, BBox, parser, and Citation UX are PDF-oriented, while most
scaled official filings are Inline XBRL HTML. A deterministic projection lets
the system preserve official HTML provenance and still reuse one page-based
evidence contract. The projection is explicitly labelled as a viewer artifact,
not an official SEC PDF.

### 7. Why PyMuPDF?

It provides deterministic page/block geometry, text extraction, rendering, and
PDF generation in one pinned runtime. The project validates output bytes and
parser fingerprints; the reason is reproducibility and coordinate ownership,
not a universal claim that it parses every financial PDF best.

### 8. What is DocumentIR?

It is the parser-independent canonical representation of pages, text blocks,
tables/artifacts, geometry, source identity, and parser identity. Chunking and
Citation logic consume DocumentIR instead of coupling directly to PyMuPDF
objects.

### 9. How do you handle partial parsing?

Parse status and quality are explicit. Missing or conflicting Source, Viewer,
IR, ChunkSet, vector, or index identities make the pipeline partial/failed; the
UI does not show READY and validation fails closed.

## Chunking

### 10. Why Parent-Child chunking?

Small Children improve retrieval precision, while larger structural Parents
restore section/table context for generation. The selected design avoids using
one chunk size for both ranking and answer context.

### 11. Why not fixed-size chunks only?

Fixed chunks are a useful baseline but can split headings, table explanations,
and accounting definitions. AlphaLens keeps them as an ablation; the product
path uses structural boundaries plus bounded overlap and Parent expansion.

### 12. Why not semantic segmentation?

Semantic segmentation adds embedding/model sensitivity before the retrieval
experiment and makes boundaries harder to reproduce. Financial Filing
structure already provides strong headings, blocks, pages, and tables. It can
be revisited only if held-out evidence shows structural chunking is the main
failure source.

### 13. How do you prevent Parent expansion from blowing the token budget?

Retrieve and rank Children first, group by Evidence/Parent, deduplicate, apply
neighbor limits, preserve source order, and compile a bounded ContextPack with
coverage and token accounting. Parent expansion is not “append every parent.”

## Embedding, search, and reranking

### 14. Why Elasticsearch instead of pgvector or a dedicated vector database?

The project needs SmartCN BM25, metadata filters, dense HNSW, immutable index
metadata, and explainable lane-level Debug. Elasticsearch provides those in one
rebuildable index. At this corpus size, adding Milvus would increase operations
surface without solving a measured problem; pgvector would simplify storage but
weaken the full-text/Debug story.

### 15. Why application-layer RRF?

It makes BM25 and Dense contributions, ranks, missing-lane behavior, and fusion
parameters visible and testable. It also avoids depending on an Elasticsearch
feature/version for the core ranking contract.

### 16. Why Qwen3-Embedding-0.6B?

It was selected from pinned ONNX CPU candidates through held-out evaluation and
runtime constraints, not from popularity. The final corpus reuses the accepted
candidate/revision/runtime fingerprint and publishes a separate index identity.

### 17. Why is no reranker enabled?

Both frozen Cross-Encoder candidates were evaluated on the same RRF candidate
pool and failed a pre-registered non-regression gate. Keeping RRF is the correct
engineering result. A component is not valuable merely because it makes the
architecture look more advanced.

### 18. How do you evaluate retrieval?

Stable Evidence IDs map to source Block/page/quote identities, not mutable
Chunk IDs. Reports separate BM25, Dense, RRF, and reranker metrics by split and
category and preserve every query’s expected/actual ranking. The one-time Final
RRF Recall@10 is `0.952830` overall and `0.966667` on 15 eligible final-test
Cases, with zero RRF Zero-Hit Cases; one temporal Case remains at `0.5` recall.

### 19. How do you avoid evaluation leakage?

Companies and event chains belong to one split. Final-test IDs are sealed from
Smoke, ablations, thresholds, and model selection. Final execution requires a
clean commit and an explicit “thresholds frozen before final” flag.

## Temporal and correction logic

### 20. What does As-Of mean in the system?

It is an availability cutoff applied before retrieval. The temporal service
selects documents that were public by that timestamp and records current/prior
relationships; future documents never enter the candidate set.

### 21. Why is `PROGRESSES` not the same as supersession?

A later quarterly Filing continues a reporting sequence but does not invalidate
all facts in the previous Filing. Supersession and correction require stronger,
typed evidence. Conflating them would erase valid historical context.

### 22. How are corrections represented?

As immutable documents plus typed relations and field-scoped CorrectionItems.
The resolver tracks reported, corrected, adopted values, effective time,
supporting Evidence, and conflict state. Unrelated original fields remain valid.

### 23. What happens when two corrections conflict?

The resolver refuses to silently merge them. It returns an explicit conflict or
abstention state with both Evidence paths. The UI shows the discrepancy instead
of choosing a value based on document order.

## Agent and market calculation

### 24. Why one Agent rather than multiple Agents?

The task needs a bounded sequence of four typed operations, not open-ended role
coordination. One explicit state machine is easier to test, recover, audit, and
explain. Multi-Agent orchestration would add nondeterminism without a measured
quality gain.

### 25. What tools can the Agent call?

`search_documents`, `inspect_document_artifact`, `query_market_data`, and
`calculate_event_return`. Arguments are typed and bounded. There is no arbitrary
SQL, Python, shell, browser, filesystem, or network tool.

### 26. Why separate planning from answer generation?

Planning chooses the route and typed operations; answer generation consumes an
already validated ContextPack. This prevents prose-generation failures from
changing deterministic tool behavior and makes each stage independently
evaluable.

### 27. Why not let the model calculate returns?

Trading sessions, corporate-action adjustment, baselines, and arithmetic are
deterministic. A read-only SQL template and calculation function produce a
reproducible ledger; the answer layer can explain the result but cannot replace
it.

### 28. How is SQL secured?

The tool selects from allowlisted parameterized templates under a separate
read-only database role, statement timeout, row cap, and audit record. User or
model text never becomes a SQL fragment.

## Durable execution and frontend state

### 29. Why move execution out of FastAPI background threads?

API restarts would lose in-memory work and ownership. PostgreSQL-backed Jobs
with an independent Worker provide durable state, leases, retries, cancellation,
and recovery while keeping deployment simple.

### 30. What delivery guarantee do Jobs provide?

At-least-once execution with idempotent checkpoints and terminal transitions.
The system does not claim exactly-once side effects; it designs every tool and
event reducer to tolerate retry.

### 31. How does SSE recovery work?

Events are durable and ordered. The client tracks Task and sequence/cursor,
ignores duplicates, reconnects with the last accepted cursor, and requests a
snapshot when it detects a gap. The API can restart because it replays from
PostgreSQL.

### 32. What was the hardest frontend part?

Combining durable snapshots and streaming deltas without double-applying state;
restoring deep-linked Citations; transforming normalized BBoxes at arbitrary
PDF.js zoom; and coordinating answer, timeline, chart, Evidence, Debug, and
error states without letting one failure blank the whole page.

### 33. Why not stream answer tokens?

Unvalidated tokens can expose wrong numbers and fabricated Citations. AlphaLens
streams process state and tool progress, then emits the final structured answer
only after Citation, numeric, and temporal validation.

## Citation and validation

### 34. How do you stop the model from inventing Citations?

The provider may output only allowlisted Evidence/Citation IDs. URLs, page
numbers, quotes, BBoxes, dates, and calculation identities come from server
records. Unknown IDs or unsupported claims fail validation.

### 35. What is Claim-Level Citation?

Each material claim carries its own Citation references instead of one source
list at the bottom. That lets the UI jump from a specific number or statement to
the exact PDF region or calculation ledger.

### 36. Which validators run?

Schema, Citation ID/support, numeric value, temporal/As-Of, and bounded quote
validation. Visual numeric values additionally require exact accepted table
Cell mapping. Validation failure produces a typed failure or abstention, not a
best-effort answer.

## Multimodal

### 37. Why selective multimodal instead of processing every page?

Most questions are answered from text, and full-document vision is expensive
and difficult to audit. AlphaLens first retrieves text, then permits at most one
accepted target page/region when chart or table structure adds evidence.

### 38. How is a visual number trusted?

The chart/table Artifact is immutable, the page and BBox are server-owned, and
every result value must map to a known same-page table Cell with title/unit
context. If the mapping fails, the numeric answer is withheld.

### 39. Did a real VLM pass?

No. The accepted path uses a deterministic offline adapter to prove routing,
Artifact, validation, and fallback contracts. The UI and reports explicitly
mark real VLM execution and production approval false.

## Eval, security, and operations

### 40. What is in the 200-Case Dataset?

Single-document facts, temporal/version questions, Agent/market calculations,
multimodal Evidence, abstention/clarification, and hard-negative/security Cases
across development, held-out, sealed final-test, and adversarial splits.

### 41. How are Bad Cases handled?

Each Case keeps expected and actual Evidence, answer status, validators, Trace,
split/category metadata, and immutable run identity. Bounded human notes and
resolution status live in PostgreSQL with row-version checks; labels remain
unchanged.

### 42. What do the performance numbers mean?

They are local single-node measurements with machine/runtime identity, method,
sample count, concurrency, and P50/P95. They are evidence for this demo setup,
not a cloud or production SLA. Do not hide the main miss: Hybrid Retrieval P95
is `4255.665 ms`, above the PRD's initial `800 ms` development target, while
request creation, routing, market calculation, text-task, Citation, and selected
visual samples remain explicitly reported on their own clocks and scopes.

### 43. How do Guest/Admin and CSRF work?

The local Admin secret is verified in constant time. A signed HttpOnly cookie
stores bounded session state; mutations require a matching double-submit CSRF
token. Guest requests cannot read protected Eval or operations payloads.

### 44. Can the operations page execute a command?

No. Its request schema allows exactly one enum action and rejects extra fields
with 422. Verify is a bounded API hash check; four rebuild actions require an
explicit local fixed CLI; delete is always blocked and audited.

### 45. Why is re-embed corpus-wide?

The accepted embedding Manifest binds all 123 documents and ordered Child IDs.
A per-document mutation would create a partially mixed identity. Until an
incremental Manifest/index design is separately accepted, re-embed and reindex
verify or publish the complete immutable corpus.

## Tradeoffs and future work

### 46. What would you improve first with more time?

Only after studying final Bad Cases: improve the dominant failure source, such
as query normalization, source extraction, or Evidence grouping. Do not answer
“add GraphRAG” without showing that relationship traversal is the measured
bottleneck.

### 47. When would GraphRAG become reasonable?

When questions require multi-hop traversal over a broad, stable entity/event
graph and graph extraction/disambiguation quality can be evaluated separately.
Current core questions are better represented by typed document/event relations
and still require source-level Citations.

### 48. When would you replace Elasticsearch?

If measured vector scale, tenancy, latency, or operational constraints exceed
its accepted profile. A migration decision should compare full-text quality,
metadata filters, vector performance, observability, backup, and team cost—not
just vector QPS.

### 49. How would you add a real Answer Model?

Create a provider adapter and frozen prompt identity, run it on non-final splits,
compare citation/numeric/temporal/abstention quality and cost, freeze thresholds,
then execute a new sealed final gate. Never replace the deterministic adapter
and inherit its PASS status.

### 50. What is the strongest project lesson?

RAG quality is a chain of identities and failure boundaries. A sophisticated
retriever is not enough if source versions leak, calculations are
nondeterministic, Citations are model-authored, jobs disappear on restart, or
metrics cannot be reproduced.

### 51. What final numbers are safe to quote?

Use only these with their denominators and boundaries: 123 documents, 58,269
Children, 200 Dataset Cases, Final RRF Recall@10 `0.966667` over 15 eligible
final-test retrieval Cases, Unified `190 / 200` PASS, 10 retained Bad Cases,
7/7 local recovery probes, and 14/14 fixed security Cases. Also state that real
Answer LLM/VLM, reranker, SLA, and production approval remain disabled.

### 52. Why do final reports have different Git SHAs?

The sealed Retrieval gate executed first and must remain immutable. Unified,
Performance, and Security were composed on a later clean release revision, and
M23 Operations/Compose/browser evidence ran on another later revision. ADR-0027
and ADR-0028 connect stages through canonical report fingerprints rather than
falsely claiming one SHA or reopening the holdback.

### 53. Is AlphaLens a company internal project?

No. Describe it as an independently built public-data prototype inspired by the
workflow problems seen in event research and AI full-stack work. Do not claim
internal source code, private data, production users, company ownership, or a
trading deployment. The honest value is the architecture, implementation,
measured evidence, and tradeoffs you can personally explain.

### 54. How can the project be “complete” if one latency target was missed?

Completion is scoped to the frozen functional, acceptance, selected A/B/D, and
local-delivery plan. Performance evidence was required and is complete, but its
Hybrid Retrieval observation did not meet the aspirational target. The matrix
labels it “Measured with known gap,” not “Accepted.” Product completion does not
turn an unmet optimization target into an SLA pass.

### 55. How can a reviewer verify the project quickly?

Show the `/research`, Task, `/corrections`, `/multimodal`, `/eval`, and
`/operations` paths; open one Citation and one retained Bad Case; then run the
read-only M21/M22/M23 Validators. The sealed Final writer is never rerun. The
acceptance matrix maps all 42 FRs, 7 ACs, NFRs, and Stage 0-6 to the files and
runtime evidence.

## Evidence map for follow-up questions

| Topic | Primary evidence |
|---|---|
| Architecture | `docs/architecture/AlphaLens-system-architecture.md` |
| Data scope | `data/corpora/alphalens-final-corpus-v1.json` |
| Chunk/Embedding/Retrieval | M8–M11 ADRs and immutable Eval reports |
| Durable execution | M17 plan, tests, Validator, Task history |
| Market tool | M18 ADR, SQL safety tests, completed Task |
| Correction | M19 Eval report and `/corrections` |
| Multimodal | M20 Eval report and `/multimodal` |
| Unified Eval | `data/eval/runs/unified-eval-v1.json` |
| Security/performance | M22 reports and `/eval` |
| Operations | M23 report, ADR-0024, `/operations` |
| Honest boundaries | `CAPABILITY-AND-NON-CLAIM-LEDGER.md` |
