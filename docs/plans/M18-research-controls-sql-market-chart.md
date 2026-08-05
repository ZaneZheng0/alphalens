# M18 Research Controls, SQL Market Tool, and Chart

- Status: Completed local acceptance
- Started: 2026-08-05
- Completed: 2026-08-05
- Parent roadmap: `docs/plans/PROJECT-COMPLETION-ROADMAP.md`
- Frozen upstream baseline: M17 commit `3675407`

## Objective

Complete the technical review-facing research-control and market-analysis slice without
changing the immutable M14/M15 evaluation identities:

```text
question + structured filters
→ normalized QueryBundle and final metadata filter
→ durable four-tool Agent execution
→ allowlisted read-only PostgreSQL market query
→ deterministic 5 / 10 / 20 / bounded-custom event calculation
→ validated answer + accessible ECharts exploration
→ history / rerun / failed-step retry / Trace-ID UX
```

## Compatibility rule

`single-agent-tools-v1`, `filing_event_market_snapshot_v1`, and
`structured-answer-validation-v1` remain frozen for M14/M15 Validators. M18
adds a layered `research-controls-sql-market-v1` Config, a new SQL market seed,
and a v2 Answer Config. Existing frozen Cases continue to call the original
planner path without M18 overrides.

## Shared contracts

- extend `ResearchFilters` additively with event type, document type, event
  window, and benchmark;
- preserve one-company Agent execution and reject contradictory query/filter
  combinations;
- persist a normalized QueryBundle with request source, route, company, date
  range, As-Of, event/document types, benchmark, window, and the final Metadata
  Filter;
- widen only the event-window and benchmark value domains needed by M18;
- keep the four Tool names, order, call IDs, maximum call count, and server-owned
  Citation rules unchanged.

## PostgreSQL market boundary

M18 owns these relational objects:

- `market_datasets`: immutable seed identity and provider boundary;
- `market_instruments`: equity/benchmark/index metadata;
- `market_sessions`: canonical trading sessions;
- `market_daily_prices`: one adjusted close per instrument/session/dataset;
- `market_event_documents`: supported Filing event anchors and benchmark map;
- `market_query_audits`: append-only template, parameter fingerprint, row count,
  duration, status, and public error code;
- additive Task QueryBundle and lineage columns.

The runtime SQL Tool must use a separate `alphalens_market_reader` login whose
default transaction is read-only. Only a server-owned parameterized template
may query the allowlisted tables/columns. Every call applies a local statement
timeout and row cap. User text can never become SQL identifiers or SQL source.

## Event calculation

- presets: 5, 10, and 20 post-publication aligned sessions;
- custom: 1-20 sessions;
- baseline: latest aligned adjusted close on or before publication;
- first event session: first aligned session strictly after publication when no
  intraday release timestamp exists;
- missing data: inner-join symbol and benchmark sessions and disclose dropped
  or unavailable sessions;
- calculation remains deterministic and is never delegated to the model;
- API result exposes start/end prices, adjustment type, formula, benchmark,
  query template/audit identity, missing-session policy, and a server-computed
  cumulative/excess series for chart exploration.

## Task operations

- rerun creates a new durable child Task with the same submitted request;
- failed-step retry creates a new durable child Task, imports only validated
  completed checkpoints before the failed call, and resumes from that call;
- imported checkpoints are revalidated and identified in public Events;
- history exposes lineage, filters, outcome, attempts, and Trace ID;
- terminal errors always render the Task Trace ID; API errors include one when
  the failing Task is known.

## Frontend

- company, As-Of/date-range, event type, document type, benchmark, and
  5/10/20/custom-window controls;
- Enter submits and Shift+Enter inserts a newline;
- submitted and normalized filters are shown separately;
- `MarketEventChart` consumes only normalized server data and provides tooltip,
  zoom, price/cumulative/excess modes, event marker, and visible window;
- chart failure cannot block the answer, Citations, or PDF Evidence;
- recent Task history, task navigation, rerun, retry, cancellation, and Trace-ID
  errors remain usable at desktop and mobile breakpoints.

## Acceptance

1. structured controls are jointly submitted, persisted, restored, and visible;
2. date/document/company filters change or reject the retrieval scope rather
   than acting as decorative UI;
3. the reader role can select allowlisted market rows but cannot insert, update,
   delete, create, alter, or drop;
4. a real Compose Task completes a 20-session SQL-backed calculation and emits
   one successful query-audit row;
5. 5/10/20/custom calculations pass deterministic unit and integration Cases;
6. missing baseline, insufficient sessions, misaligned data, invalid benchmark,
   oversized window, and SQL timeout/row-cap paths fail closed;
7. rerun creates a new full Task; failed-step retry reuses only safe completed
   checkpoints and creates a distinct Task lineage;
8. ECharts renders non-blockingly, is keyboard/assistive-text accessible, and
   does not introduce page-level horizontal overflow;
9. all M7/M10-M17 frozen Validators continue to pass.

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/validate_m14_single_agent.py
uv run python scripts/validate_m15_answer_validation.py
uv run python scripts/validate_m17_durable_execution.py
uv run python scripts/validate_m18_research_controls_sql_chart.py
docker compose config --quiet
```

## Explicit non-claims

- the SQL seed is an immutable offline research fixture, not a live market-data
  service or production feed;
- SPY, XLK, and SOXX are bounded benchmark choices, not proof of a complete
  industry-index universe;
- frontend chart exploration does not change the validated answer window and
  performs no authoritative return calculation in the browser;
- correction-aware RAG, selective multimodal Evidence, final corpus scale, and
  production SLA/security approval remain M19-M23.

## Completion evidence

- 52 frontend tests and 278 Python tests passed;
- Ruff, Pyright, frontend build, OpenAPI/TypeScript byte-stability, and Compose
  configuration passed;
- M7, M9, M10, M11, M12, M13, M14, M15, M17, and M18 Validators passed;
- a real 20-session Compose Task, reader-role privilege probes, rerun,
  failed-step retry, timeout failure, and query-audit persistence passed;
- desktop `1280 x 900` and mobile `390 x 844` browser acceptance passed with no
  page-level horizontal overflow or console warning/error;
- human-readable evidence is recorded in
  `docs/eval/M18-research-controls-sql-market-chart.md`.
