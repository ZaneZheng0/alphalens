# ADR-0018: PostgreSQL Durable Task and Job Queue

- Status: Accepted
- Date: 2026-08-04
- Owners: AlphaLens

## Context

M14-M16 execute Agent Tasks in an API-process `ThreadPoolExecutor` and keep
Task, Tool Call, Event, Answer, and Citation state in memory. Browser refresh
and SSE reconnect work only while that API process remains alive. PostgreSQL is
present in Compose but unused by the application, and the independent Worker
only emits heartbeat logs.

The PRD requires a PostgreSQL P0 Job Table, `FOR UPDATE SKIP LOCKED`, leases,
heartbeat, bounded retry, idempotent handling, durable Task Events, cancellation,
and disconnect/restart recovery. Adding Redis or a separate queue would expand
the operational surface without being required for the single-node P0 system.

## Decision

Use PostgreSQL as both durable execution repository and bounded Job queue.

1. SQLAlchemy 2.x synchronous repositories are shared by API and Worker.
2. psycopg 3 is the PostgreSQL driver.
3. Alembic owns all schema changes.
4. API Task creation atomically inserts Task, first Event, and one Job.
5. The independent Worker short-polls and claims with
   `SELECT ... FOR UPDATE SKIP LOCKED`.
6. Job semantics are at-least-once with lease expiry, heartbeat, finite retries,
   idempotency keys, and durable attempt history.
7. Task Events are append-only with `UNIQUE(task_id, sequence)`; SSE reads them
   directly from PostgreSQL.
8. Completed Tool Call checkpoints are immutable and revalidated before reuse
   after recovery.
9. API and Worker use the same database-backed repository in Compose; unit
   tests may inject the existing in-memory repository.
10. Redis remains a later optional optimization, not a correctness dependency.
11. One public Task reconstruction reads the Task projection, Tool checkpoints,
    and Event tape in one SQL statement. Multiple READ COMMITTED statements are
    not allowed because a concurrent checkpoint can otherwise expose mixed row
    versions and a transient invalid Snapshot.

## Alternatives considered

### Keep the API thread pool and periodically serialize Snapshots

Rejected because an API restart still kills active execution, writes can lose
the exact event/tool boundary, and it does not exercise the independent Worker.

### Redis queue or Redis Streams

Rejected for P0 because PostgreSQL is already required, the workload is bounded,
and durable relational constraints are more important than high fan-out.

### Celery/RQ/Arq

Rejected because framework retry/result semantics would obscure the explicit
lease, idempotency, Event, and Tool checkpoint design that this project needs to
demonstrate.

### Exactly-once execution

Rejected as an unsupported distributed-systems claim. External process death
can occur after a Tool side effect and before its checkpoint. M17 therefore
keeps Tools read-only or deterministic/idempotent and states at-least-once
semantics explicitly.

### PostgreSQL LISTEN/NOTIFY

Deferred. Short polling is simpler and sufficient for P0. LISTEN/NOTIFY or
Redis Streams may later reduce wake-up latency but cannot replace durable rows.

## Consequences

### Positive

- API and Worker restarts no longer erase completed Tasks or SSE history;
- database constraints become authoritative for sequence and idempotency;
- Worker concurrency can be demonstrated without microservices or Redis;
- retry and recovery behavior is inspectable in the same Trace UI;
- PostgreSQL already exists in local Compose and CI.

### Trade-offs

- execution code must checkpoint more frequently and reconstruct typed state;
- lease duration and heartbeat must be configured carefully;
- sync database calls consume Worker threads/process time;
- PostgreSQL integration acceptance remains necessary because SQLite cannot
  prove `SKIP LOCKED` behavior;
- bounded Task reads intentionally join Tool and Event rows into one statement;
  this creates a small bounded cross product but preserves one statement
  snapshot without serializing API readers behind Worker checkpoints;
- schema evolution now requires reviewed migrations.

## Revisit when

- queue depth or SSE fan-out makes short polling materially expensive;
- multiple deployment regions require a stronger coordination design;
- non-idempotent external write Tools are introduced;
- measured M22 load shows PostgreSQL queue contention;
- a managed production queue becomes an explicit product requirement.
