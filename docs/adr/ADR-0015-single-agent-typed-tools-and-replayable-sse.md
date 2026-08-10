# ADR-0015: Use one explicit Agent state machine with typed tools and replayable SSE

- Status: Accepted
- Date: 2026-08-03

## Context

M12 and M13 already provide a bounded Query Router, real hybrid retrieval,
ContextPack, and Temporal As-Of resolution. The next requirement combines
document evidence with deterministic market-data calculations while making
each public operation observable to the frontend.

A free-form ReAct loop, arbitrary SQL/Python tools, or a framework-driven
multi-Agent graph would weaken the existing safety and provenance boundaries.
Streaming unvalidated answer tokens would also make reconnect and validation
semantics ambiguous.

## Decision

1. Use one custom Python explicit state machine.
2. Treat simple `text_rag` and `temporal_rag` questions as direct retrieval;
   only `agentic_mixed` filing-event-return queries enter M14.
3. Require exactly one supported company and an explicit As-Of event anchor.
4. Register exactly four allowlisted tools:
   `search_documents`, `inspect_document_artifact`, `query_market_data`, and
   `calculate_event_return`.
5. Validate every tool input and output with strict Pydantic contracts.
6. Let `search_documents` call only the existing controlled retrieval Adapter;
   it cannot submit Elasticsearch DSL.
7. Let `inspect_document_artifact` inspect only Evidence returned by the
   current task.
8. Let `query_market_data` read only a versioned local snapshot and never
   perform runtime network requests.
9. Let `calculate_event_return` consume only a validated prior market-data
   result and use a deterministic formula.
10. Limit a task to four tool calls, two retrieval rounds, one rewrite, 60
    seconds, and independent tool timeouts.
11. Persist task events in a thread-safe process-local repository for M14 and
    make SSE a read-only replay/live view over that repository.
12. Key events and frontend reduction by task ID plus sequence; duplicate
    events are ignored and gaps trigger snapshot recovery.
13. Add `task.completed` as the terminal M14 event because generated answers
    remain disabled.
14. Never stream unvalidated answer tokens. M15 will emit the final
    `answer.completed` object only after validators pass.

## Rejected alternatives

### LangGraph or a multi-Agent framework

Rejected for P0 because the state space is small, the tool budget must be
obvious, and framework persistence/graph abstractions do not improve this
bounded workflow.

### Arbitrary SQL or Python tools

Rejected because they expand the security boundary, weaken auditability, and
are unnecessary for a fixed read/calculation workflow.

### Runtime market-data HTTP calls

Rejected for M14 because availability, provider drift, rate limits, and
unbounded destinations would make replay non-deterministic.

### Token streaming

Rejected because partial text has not passed citation, numeric, or temporal
validation and cannot be safely treated as the final answer after reconnect.

### Claiming durable task recovery immediately

Rejected for this milestone because no reviewed PostgreSQL task schema,
migration, lease protocol, or Worker recovery contract exists yet. M14 states
the process-lifetime boundary explicitly instead of implying durability.

## Consequences

- Tool selection, arguments, duration, results, failures, and cancellation are
  inspectable without exposing hidden Chain of Thought.
- SSE reconnect cannot duplicate a completed tool call.
- The project gains a strong frontend Agent timeline while retaining narrow
  server-owned execution.
- Market calculations are deterministic and reproducible over the committed
  snapshot.
- The current task store is not restart durable and must not be described as a
  production queue.
- Adding a new tool, market provider, persistence backend, or planner requires
  a new Config version and architecture review.
