# M17 Durable Task and Job Execution

- Status: Completed
- Started: 2026-08-04
- Completed: 2026-08-05
- Parent roadmap: `docs/plans/PROJECT-COMPLETION-ROADMAP.md`

## Objective

Replace the process-local Agent executor with PostgreSQL-backed Task/Event/Tool
state and a real independent Worker queue without changing the frozen M12-M16
retrieval, Agent, Answer, Citation, or PDF contracts.

```text
POST Task
→ one PostgreSQL transaction creates Task + sequence-1 Event + Job
→ independent Worker claims Job with FOR UPDATE SKIP LOCKED
→ bounded Agent runner checkpoints Task / Tool / Event state
→ lease heartbeat and cancellation checks
→ terminal Job + Task state
→ API Snapshot and SSE read only durable rows
```

Semantics are **at-least-once with idempotent checkpoints**, not exactly-once.

## Fixed upstream identities

M17 must preserve:

- M12 Controlled Retrieval Config and M9 index alias;
- M13 Temporal Config and corpus identities;
- M14 Agent Config and market snapshot identity;
- M15 Answer Config, Dataset, Report, and Run ID;
- M16 frontend Citation/PDF contract;
- existing Task/Snapshot/SSE public schemas unless a reviewed additive field is
  required for durable state disclosure.

## Architecture decision

- synchronous SQLAlchemy 2.x repository shared by API and Worker;
- PostgreSQL through psycopg 3;
- Alembic migrations checked into `infra/postgres`;
- JSON/JSONB stores versioned Pydantic payloads while searchable lifecycle
  fields remain relational columns;
- no Redis, Celery, Kafka, or external queue;
- short polling with configurable interval;
- one ephemeral migration service in Compose, not another application
  microservice;
- unit tests keep an in-memory repository; PostgreSQL-specific lease behavior
  is accepted through integration tests and Compose.

## Schema

### `research_tasks`

- `task_id` primary key;
- `trace_id` unique;
- request payload and config identity;
- status, cancellation flag, timestamps, and row version;
- plan/result/answer/validation/runtime/error/capability JSON projections;
- latest event sequence and latest job status for bounded list queries.

### `agent_tool_calls`

- `(task_id, sequence)` primary key;
- stable `call_id` and tool name;
- arguments, result, lifecycle timestamps, duration, retry count, and error;
- completed rows are immutable checkpoints and are not executed again.

### `task_events`

- `(task_id, sequence)` primary key;
- `event_id` unique;
- type, payload, timestamp, and fingerprint;
- append-only, with no update path;
- SSE reads ordered rows after a cursor.

### `jobs`

- `job_id` primary key and unique `idempotency_key`;
- `job_type`, task ID, payload, priority, status, attempts/max attempts;
- `available_at`, `locked_by`, `locked_until`, and heartbeat;
- created/started/finished timestamps and bounded public error fields.

### `job_attempts`

- `(job_id, attempt_number)` primary key;
- worker identity, lease timestamps, outcome, and redacted error;
- preserves retry/recovery audit without exposing stack traces to users.

## Execution and recovery rules

1. API Task creation is idempotent only when an explicit request idempotency key
   is supplied; otherwise a new Task is created.
2. Task, `task.created`, and Job creation commit atomically.
3. Claim selects one available or expired-recoverable Job using
   `FOR UPDATE SKIP LOCKED`.
4. Claim increments attempts and creates exactly one attempt row.
5. Worker extends the lease before each expensive stage and at a configured
   heartbeat interval.
6. API cancellation atomically sets the Task flag and cancels an unleased Job;
   a leased Worker observes cancellation before every tool and terminal stage.
7. Completed Tool Call rows are revalidated into typed outputs and skipped on
   recovery. A RUNNING tool whose result was never committed may execute again;
   all M17 tools are read-only or deterministic/idempotent.
8. Event sequence allocation is transactional and unique. Duplicate event
   insertion fails rather than renumbering silently.
9. An expired lease is recoverable until `max_attempts`; recovery appends an
   explicit public event and never hides the previous attempt.
10. Exhausted retries produce one terminal failed Task and Job with Trace ID.

## API and frontend

- existing create/get/cancel/events endpoints continue to work;
- Snapshot declares durable restart recovery truthfully;
- additive Task history endpoint returns bounded summaries;
- SSE polling reads PostgreSQL and resumes from sequence/Last-Event-ID;
- frontend reducer contract remains idempotent;
- UI adds durable Job status, attempt, Worker/lease-safe summary, retrying, and
  recovered states without exposing host secrets or stack traces.

## Acceptance

- API restart after Task completion preserves Snapshot, answer, Citations, and
  full SSE replay;
- API restart during Worker execution does not stop the Worker;
- Worker termination after a committed Tool result recovers without executing
  that completed Tool again;
- Worker termination during an uncommitted read-only Tool may repeat only that
  Tool and records another attempt;
- two Workers cannot hold the same live lease;
- stale lease recovery is bounded and visible;
- cancellation works for queued and leased Jobs;
- duplicate Task/Event/Tool rows are rejected by database constraints;
- retries are bounded and terminal failure is stable after refresh;
- Task history survives Compose restart;
- no existing M14/M15 deterministic result or M16 Citation identity changes.

## Tests

- pure repository serialization and Snapshot reconstruction;
- Task/Event/Tool uniqueness and append-only behavior;
- job claim order, lease, heartbeat, release, retry, exhaustion, and stale
  recovery;
- cancellation races;
- runner resume from completed Tool checkpoints;
- API endpoint compatibility and Task history;
- Worker loop behavior with injected clock/sleeper/processor;
- PostgreSQL integration script executed against Compose;
- browser refresh/restart/SSE acceptance.

## Verification

```powershell
uv run alembic -c infra/postgres/alembic.ini upgrade head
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
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 420
```

## Explicit non-claims

- no exactly-once guarantee;
- no Redis, distributed consensus, Kubernetes, autoscaling, or multi-region
  failover;
- no arbitrary user-supplied Job payload, SQL, code, URL, or Tool;
- no production throughput or SLA claim until M22 measurement;
- no change to deterministic Answer Provider quality claims.

## Completion evidence

- Alembic revision `0001_durable_tasks_jobs` owns Task, Tool Call, Event, Job,
  and Attempt state;
- the API creates Task + `task.created` + Job atomically and the independent
  Worker executes every Compose task;
- a real Worker was killed while `search_documents` was `RUNNING`; the same
  Task recovered on attempt `2`, attempt `1` became `LEASE_LOST`, only the
  uncommitted Tool received `retry_count=1`, and the final Snapshot retained
  26 ordered Events and six Citations;
- two live Workers processed one Job with one Attempt row and no duplicate
  lease;
- queued cancellation completed with zero attempts and no Tool rows; running
  cancellation completed after the current read-only Tool checkpoint and left
  the remaining three Tools pending;
- an API restart during Worker execution preserved the in-flight Task, while a
  previously completed Snapshot remained byte-semantically identical;
- concurrent Snapshot stress reproduced a READ COMMITTED mixed-projection bug;
  the repository now reads Task, Tool, and Event rows in one SQL statement, and
  5,177 concurrent PostgreSQL reconstruction reads completed with zero errors;
- explicit idempotency-key reuse/conflict, no-key distinct creation, bounded
  history, full SSE replay, and Compose restart persistence were accepted;
- 42 frontend tests, 252 Python tests, M7/M10-M15/M17 Validators, Ruff,
  Pyright, builds, OpenAPI regeneration, and Compose configuration passed.
