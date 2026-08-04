# M14 Single Agent + Typed Tools + Replayable SSE

- Status: Completed and verified
- Started: 2026-08-03
- Completed: 2026-08-04

## Objective

Add one bounded, inspectable Agent runtime on top of the frozen M12/M13
retrieval path without changing any M7-M13 identity.

```text
agentic_mixed query
→ deterministic route and intent gate
→ explicit single-Agent state machine
→ search_documents
→ inspect_document_artifact
→ query_market_data
→ calculate_event_return
→ structured tool result
→ replayable SSE task timeline
```

M14 intentionally stops before generated answers. It proves planning, typed
tool chaining, tool budgets, deterministic calculations, cancellation, event
replay, and frontend observability. M15 will consume the validated M14 result
and ContextPack for answer generation and validators.

Canonical acceptance artifacts:

- Dataset:
  `data/eval/gold/single-agent-tools-foundation-v1.json`
- Report:
  `data/eval/runs/single-agent-tools-foundation-v1.json`
- Human-readable record:
  `docs/eval/M14-single-agent-tools-sse.md`
- Validator:
  `scripts/validate_m14_single_agent.py`

## Supported demonstration

The P0 intent is `filing_event_return` for one AAPL or NVDA filing anchored by
an explicit As-Of date:

```text
截至 2024-08-28，NVIDIA 在 FY2025 Q2 10-Q 披露回购后，
未来两个交易日相对 SPY 的超额收益是多少？
```

The planner does not infer an unconstrained historical event. It requires:

- exactly one supported company;
- the existing investment-advice refusal boundary;
- an explicit As-Of date;
- benchmark `SPY` or the configured default;
- one to three post-publication trading sessions;
- the existing two-company, ten-Filing corpus;
- a market-data window present in the frozen M14 snapshot.

## Fixed tools

| Tool | Input boundary | Output boundary |
|---|---|---|
| `search_documents` | One company, explicit As-Of, 10-K/10-Q only | Existing M13 ContextPack and server-issued Evidence |
| `inspect_document_artifact` | A prior search call plus one returned Evidence ID | Existing document/page/Block/BBox only |
| `query_market_data` | AAPL/NVDA, SPY, bounded dates, adjusted close | Local frozen snapshot only |
| `calculate_event_return` | A prior market-data call, publication date, 1-3 sessions | Deterministic close-to-close and excess return |

No tool accepts SQL, Python, shell, browser instructions, external URLs,
arbitrary Elasticsearch DSL, arbitrary network destinations, writes, or trade
execution.

## State and event contract

Task states:

```text
QUEUED
→ PLANNING
→ RETRIEVING
→ TOOL_RUNNING
→ ASSEMBLING_CONTEXT
→ COMPLETED
```

Terminal alternatives are `PARTIAL`, `FAILED`, and `CANCELLED`.

M14 events:

```text
task.created
task.started
route.selected
retrieval.started
tool.started
tool.completed
tool.failed
retrieval.completed
context.assembled
task.completed
task.failed
task.cancelled
```

`task.completed` is an M14 extension because answer generation remains
disabled. M15 later adds `generation.started`, `validation.completed`,
`citation.resolved`, and `answer.completed`.

Every event contains task ID, trace ID, sequence, schema version, UTC
timestamp, type, payload, and a deterministic event fingerprint. Replaying
events never executes a tool.

## SSE and reconnect behavior

- REST creates the task and returns snapshot/events URLs.
- SSE accepts `after_sequence` and `Last-Event-ID`.
- Stored events are replayed in sequence before live polling.
- The stream closes after a terminal event.
- The frontend reducer is keyed by task ID and sequence.
- Duplicate events are ignored.
- Out-of-order events are buffered.
- A sequence gap triggers snapshot refetch.
- Refreshing `/tasks/:taskId` loads the snapshot before reconnecting.
- Completed tool calls are immutable and cannot be re-executed by an event
  request.

## Budgets

- maximum four tool calls;
- maximum two retrieval rounds;
- maximum one query rewrite;
- maximum 60 seconds per task;
- independent timeout for every tool;
- no unbounded retry;
- cancellation checked before and after every tool call.

## Persistence boundary

M14 uses a process-local, thread-safe task/event repository so the complete
replay contract can be tested without silently introducing an unreviewed
database migration. Refresh and reconnect work while the API process remains
alive. Restart durability, PostgreSQL Job leasing, and Worker recovery are not
claimed by M14 and require a separate migration/operational milestone.

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/validate_m13_temporal_asof.py
uv run python scripts/validate_m14_single_agent.py
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 420
```

Browser acceptance must verify:

- one NVIDIA and one Apple event-return task;
- four typed Tool Cards with sanitized arguments and structured outputs;
- event sequence and reconnect cursor;
- snapshot reload at `/tasks/:taskId`;
- clarification, refusal, tool failure, and cancellation states;
- no duplicate tool execution after SSE replay;
- 1280 px and 390 px layouts without page-level overflow;
- no browser console warnings or errors.

## Explicit non-claims

- no LLM planner;
- no generated ResearchAnswer;
- no arbitrary tool execution;
- no durable API-restart recovery;
- no complete market database;
- no intraday event-time precision;
- no production concurrency or SLA;
- no investment recommendation;
- no generalized Agent quality claim.
