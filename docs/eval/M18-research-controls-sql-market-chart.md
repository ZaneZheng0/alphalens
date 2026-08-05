# M18 Research Controls, SQL Market Tool, and Chart

- Status: Completed local acceptance
- Executed on: 2026-08-05
- Alembic revision: `0002_research_sql_market`
- Controls Config: `research-controls-sql-market-v1`
- Controls fingerprint: `e7c39bafbf328a1e78460f050f04584d85747b68cee305f6f1399c783b807b15`
- Market seed fingerprint: `a424ba5ade85954b2576172186414a2740c07917a579f192189310f929ae8d0c`

## Purpose

M18 completes the technical review-facing document-plus-market workflow on top of the
durable M17 execution boundary:

```text
question + structured controls
→ persisted submitted request
→ normalized QueryBundle and hard Metadata Filter
→ independent Worker and four Typed Tools
→ allowlisted read-only PostgreSQL market query
→ deterministic event-window calculation
→ validated ResearchAnswer and server-owned Citations
→ non-blocking ECharts exploration and PDF Evidence
```

The browser never creates SQL, selects tables, or recalculates the authoritative
return. It submits bounded values and displays the server-owned query, audit,
calculation, and chart series.

## Implemented boundary

- Company, date range, As-Of, event type, document type, benchmark, and event
  window controls are jointly submitted and persisted;
- the Snapshot exposes `submittedFilters` separately from the normalized
  QueryBundle so the UI does not infer the original request;
- contradictory company/date/document controls fail closed rather than being
  treated as decorative labels;
- presets support 5, 10, and 20 post-publication sessions; custom windows are
  limited to 1-20 sessions;
- PostgreSQL owns immutable datasets, instruments, sessions, adjusted-close
  prices, event anchors, and append-only query audits;
- the runtime uses one server-owned parameterized template,
  `aligned_adjusted_close_window_v1`;
- `alphalens_market_reader` is read-only, cannot create schema/database objects,
  cannot use temporary objects, and has a local statement timeout and row cap;
- Calculation Evidence exposes prices, benchmark, adjustment type, formula,
  missing-session policy, query audit, and server-computed cumulative/excess
  series;
- whole-task rerun and failed-step retry create distinct durable child Tasks;
- retry imports only previously completed checkpoints after Pydantic
  revalidation and emits public `tool.reused` Events;
- recent Task history exposes operation, lineage, status, attempts, filters,
  outcome, and Trace ID;
- terminal task transitions trigger one history refresh, fixing the acceptance
  regression where a completed selected Task could remain `QUEUED` in History.

## SQL safety acceptance

The M18 Compose validator verified the dedicated login as
`alphalens_market_reader` with `transaction_read_only = on`. The role could read
the 231 seeded price rows but could not insert, update, delete, create, alter,
drop, create a schema/database object, or use temporary objects. Runtime calls
record the template identity, parameter fingerprint, row count, duration,
retry count, public status, and redacted error code in `market_query_audits`.

User query text and filter values are never interpolated into SQL identifiers or
SQL source. Unsupported benchmarks, oversized windows, missing baselines,
insufficient aligned sessions, statement timeouts, and row-cap breaches return
bounded public failures with the Task Trace ID.

## Runtime acceptance

| Probe | Verified result |
|---|---|
| 20-session Compose Task | `task_c9276b3d9ae34077a134acababc870bf`; completed with SQL audit and excess return `-6.22732523%` |
| QueryBundle persistence | Submitted controls and normalized final Metadata Filter restored from PostgreSQL |
| Read-only role | `transaction_read_only=on`; no DDL/DML/temp privilege |
| Seed identity | `a424ba5a…ae8d0c`; 231 adjusted-close rows |
| Rerun | `task_d036659442644e80b65a2eb3bee32375`; distinct child Task with preserved root |
| Failed-step retry | `task_1d89888440cb46cd9337254095d5438a`; two validated checkpoints reused |
| Timeout failure | `task_21aaa930be504154857426201089eea6`; stable terminal failure and Trace ID |
| Frozen identities | M7, M9, M10, M11, M12, M13, M14, and M15 Validators remained unchanged |

The manually inspected Apple desktop Task returned AAPL `-1.65%`, SPY `4.58%`,
and excess `-6.23%` for `2025-05-02 → 2025-06-02`, with 36 returned rows under a
64-row cap. A browser-created rerun restored `RERUN`, parent/root lineage, and a
terminal History row. A browser-created retry restored
`RETRY_FAILED_STEP`, `call_03_query_market_data`, and two visible `tool.reused`
Events before completing.

## Frontend acceptance

The M18 workbench adds:

- Enter submit and Shift+Enter newline behavior;
- structured controls with deterministic presets and bounded custom input;
- Submitted Request / Normalized QueryBundle comparison, field-source ledger,
  warnings, final Metadata Filter, and Config fingerprint;
- accessible Price, Cumulative Return, and Excess Return ECharts modes;
- event/baseline markers, window end, tooltip, drag/wheel zoom, keyboard metric
  switching, and server-authority disclosure;
- non-blocking chart failure isolation;
- recent durable history, task navigation, rerun, failed-step retry, lineage,
  cancellation, and Trace-ID errors.

At a `1280 x 900` viewport, root/body client and scroll widths were both `1265`.
All three chart modes reported `aria-pressed=true` after activation. At a
`390 x 844` viewport, root/body client and scroll widths were both `375`.
Controls, History, QueryBundle, Chart, and Citation regions each stayed within
the page width; chart and PDF rails retained only intentional internal scroll.
The PDF page and normalized BBox overlays rendered at mobile width. Browser
warning/error logs were empty.

## Repository verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/validate_m7_temporal_foundation.py
uv run python scripts/validate_m9_index_foundation.py
uv run python scripts/validate_m10_hybrid_retrieval.py
uv run python scripts/validate_m11_reranker_selection.py
uv run python scripts/validate_m12_controlled_retrieval.py
uv run python scripts/validate_m13_temporal_asof.py
uv run python scripts/validate_m14_single_agent.py
uv run python scripts/validate_m15_answer_validation.py
uv run python scripts/validate_m17_durable_execution.py
uv run python scripts/validate_m18_research_controls_sql_chart.py
docker compose config --quiet
```

The accepted suite contained 52 frontend tests and 278 Python tests. Ruff,
Pyright, OpenAPI export, TypeScript generation, frontend/API builds, all listed
Validators, Compose configuration, desktop browser acceptance, and mobile
browser acceptance passed. OpenAPI JSON and generated TypeScript declarations
were byte-stable after regeneration.

## Explicit non-claims

- the SQL seed is an immutable offline fixture, not live market data;
- the bounded SPY/XLK/SOXX choices are not a complete benchmark universe;
- browser chart exploration does not change the validated answer;
- the deterministic offline Answer Provider did not call a cloud or local
  generative model;
- observed single-machine timings are not P50/P95/P99, throughput, SLA, or cost
  evidence;
- the corpus remains the two-company foundation, not the PRD final data scope;
- correction-aware resolution, selective multimodal Evidence, final corpus
  scale, security/performance approval, and document operations remain M19-M23.
