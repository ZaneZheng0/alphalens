# ADR-0019: Read-Only PostgreSQL Market Tool

- Status: Accepted
- Date: 2026-08-05
- Owners: AlphaLens

## Context

M14-M17 read a small committed JSON market snapshot inside the Tool Adapter.
That proves deterministic event-return calculation but does not prove the PRD
SQL safety boundary, additional event windows, market-calendar alignment, query
auditing, or a chart-ready result contract. Allowing an Agent or user to emit
SQL would create an unnecessary code-execution and data-access surface.

## Decision

1. Keep the original M14 snapshot and Config immutable for frozen Validators.
2. Add a separate immutable M18 normalized market seed loaded idempotently into
   PostgreSQL by the migration/bootstrap job.
3. Create a dedicated `alphalens_market_reader` login with default read-only
   transactions and SELECT grants only on the M18 market tables.
4. Execute exactly one server-owned SQL template identified by version. Bind
   symbol, benchmark, dates, and row limit as parameters; never interpolate user
   values into SQL source or identifiers.
5. Apply `SET TRANSACTION READ ONLY`, a local statement timeout, and a bounded
   result limit on every Tool invocation.
6. Keep query auditing in a writer-owned append-only table. The reader login has
   no access to write that audit row.
7. Use adjusted close, aligned common sessions, and one deterministic
   close-to-close formula for the accepted result.
8. Return normalized observations to the existing deterministic calculation
   Tool. The browser receives only server-computed chart points.

## Alternatives considered

### Continue reading JSON in the Worker

Rejected for M18 because it cannot prove database privileges, parameterized SQL,
statement timeout, row cap, or query audit behavior.

### Let the model generate SQL

Rejected. The workload needs a small fixed query surface; model-generated SQL
would add injection, schema-discovery, privilege, and non-determinism risks with
no product benefit.

### Give the Worker application role SELECT access and rely on code review

Rejected because a real database privilege boundary is stronger and directly
testable. The queue/checkpoint writer and market reader therefore use different
credentials.

### Query an external market API during each research task

Rejected because the PRD requires offline reproducibility and because external
availability, revisions, rate limits, and latency would make Task replay
non-deterministic.

## Consequences

### Positive

- SQL safety becomes an executable database property rather than a UI label;
- market queries are reproducible, bounded, versioned, and auditable;
- 5/10/20/custom windows share one deterministic session policy;
- the same normalized output can drive the answer, Calculation Evidence, and
  ECharts without browser-side finance logic.

### Trade-offs

- Compose bootstrap must create/grant a second role and seed immutable rows;
- local tests need both writer and reader database URLs for full acceptance;
- a new market dataset or formula requires a reviewed version and migration or
  reseed process;
- the current fixture remains intentionally narrower than the M21 final corpus.

## Revisit when

- M21 introduces a larger exchange/calendar/industry-index universe;
- measured M22 load justifies partitioning, Parquet, or a columnar analytics
  store;
- production authentication requires per-tenant market entitlements;
- a new calculation cannot be represented safely by an allowlisted template.
