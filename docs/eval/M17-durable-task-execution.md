# M17 Durable Task and Job Execution

- Status: Completed local acceptance
- Executed on: 2026-08-05
- Alembic revision: `0001_durable_tasks_jobs`
- Task store: `postgresql_job_table_v1`
- Execution semantics: at-least-once with idempotent checkpoints

## Purpose

M17 replaces the API-process executor with a durable PostgreSQL Job Table and
an independent Worker while preserving the frozen M12-M16 retrieval, Agent,
Answer, Citation, and PDF contracts:

```text
POST Task
→ one transaction writes Task + sequence-1 Event + Job
→ Worker claims with FOR UPDATE SKIP LOCKED
→ lease heartbeat and lease-fenced checkpoints
→ typed Tool and append-only Event persistence
→ validated Answer checkpoint
→ durable Snapshot, history, and replayable SSE
```

The implementation does not claim exactly-once execution. A Worker can die
after a read-only or deterministic Tool has executed but before its checkpoint.
Only completed immutable Tool checkpoints are skipped; an uncommitted running
Tool may execute again within the bounded retry policy.

## Implemented boundary

- `research_tasks`, `agent_tool_calls`, `task_events`, `jobs`, and
  `job_attempts` are created by Alembic;
- Task creation atomically writes the first Event and Job;
- explicit `Idempotency-Key` reuse returns the original Task, while a different
  request with the same key returns HTTP 409;
- requests without a key always create distinct Tasks;
- Job claim uses `FOR UPDATE SKIP LOCKED`, a lease token, heartbeat, attempt
  ledger, stale-lease recovery, and a maximum of three attempts;
- every Worker checkpoint is fenced by its current lease;
- completed Tool checkpoints are immutable and revalidated through their
  Pydantic input/output contracts before recovery reuse;
- Events are append-only and sequence allocation is transactional;
- queued and leased cancellation are both durable;
- Snapshot, bounded history, and SSE read PostgreSQL rather than process memory;
- public errors remain redacted and do not expose Worker host data or traces.

## Snapshot consistency regression

The first PostgreSQL acceptance exposed a real READ COMMITTED race. `get_task`
originally read the Task row, Tool rows, and Event rows with three statements.
A checkpoint commit between statements could return an old
`latest_event_sequence` with a newer Event tape, causing a transient
`agent_task_checkpoint_invalid` response.

The failure was reproduced with concurrent API and repository polling. The
repository now reads the Task projection, Tool rows, and Event rows in one SQL
statement snapshot. A post-fix stress run reconstructed the in-flight Task
5,177 times across eight readers with zero contract failures. The Compose
validator also runs six concurrent Snapshot readers during every accepted Task.

## Runtime acceptance

| Probe | Verified result |
|---|---|
| Normal durable execution | Task and Job `COMPLETED`; 4/4 Tools; 23 Events; 6 Citations |
| API restart after completion | Snapshot JSON remained byte-semantically identical |
| API restart during execution | Worker continued; Task finished with 23 Events and 6 Citations |
| Worker kill during Tool | Same Task recovered on attempt 2; first Tool retry count `1` |
| Attempt history | Attempt 1 `worker-crash / LEASE_LOST`; attempt 2 `worker-main / COMPLETED` |
| Recovery audit | `task.recovered`; recovery count `1`; final Event count `26` |
| Two live Workers | One Job produced exactly one Attempt row and one completing Worker |
| Queued cancellation | Task/Job `CANCELLED`; attempts `0`; no Tool rows |
| Running cancellation | Attempts `1`; first Tool completed; remaining three stayed pending |
| Explicit idempotency | same payload reused; changed payload returned 409 |
| No-key creation | two requests created different Task IDs |
| History persistence | bounded history retained pre-restart and recovered Tasks |
| SSE replay | ordered replay matched Snapshot Events exactly |

The crash probe used Task
`task_516caaed1b854993ac0fddb47c0535eb`. The first Worker was killed while
`search_documents` was `RUNNING`; after lease expiry and container-engine
recovery, the normal Worker claimed the same Job rather than creating another
Task.

## Frontend acceptance surface

The M17 Flight Recorder adds:

- PostgreSQL durable status;
- Job status and attempt/max-attempt display;
- recovery count and Tool retry count;
- `task.recovered` and `job.retrying` Event labels;
- explicit `at-least-once`, `lease fenced`, and `replayable` disclosures;
- the existing M16 Claim/Citation/PDF workflow without changing Citation IDs.

Browser acceptance used the recovered crash Task above rather than a synthetic
frontend fixture. At a `1280 x 900` viewport the document root and body both
measured `1265 / 1265` client/scroll width; the PDF canvas overflow remained
inside `pdf-evidence__viewport`. At a `390 x 844` viewport the document root and
body both measured `375 / 375`; the Tool chain, state rail, Citation rail, and
retrieval protocol retained only their intentional internal horizontal scroll.
The page restored attempt `2/3`, recovery count `1`, Tool retry `1`, all 26
Events, six Claims/Citations, and PDF 20 with six BBox overlays. Browser warning
and error logs were empty at both breakpoints.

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
uv run python scripts/validate_m10_hybrid_retrieval.py
uv run python scripts/validate_m11_reranker_selection.py
uv run python scripts/validate_m12_controlled_retrieval.py
uv run python scripts/validate_m13_temporal_asof.py
uv run python scripts/validate_m14_single_agent.py
uv run python scripts/validate_m15_answer_validation.py
uv run python scripts/validate_m17_durable_execution.py
docker compose config --quiet
```

The accepted suite contained 42 frontend tests and 252 Python tests. Ruff,
Pyright, OpenAPI generation, TypeScript generation, both builds, all listed
Validators, and the real PostgreSQL/Worker validator passed.

## Explicit non-claims

- no exactly-once execution, distributed consensus, multi-region failover, or
  Kubernetes;
- no Redis/Celery/Kafka correctness dependency;
- no measured queue throughput, P50/P95/P99, SLA, or autoscaling claim;
- no non-idempotent write Tool;
- no SQL-backed market tool yet; M18 still owns that migration;
- no claim that the deterministic offline Answer Provider measures arbitrary
  generative-model quality;
- no production approval, final third-company split, correction-aware RAG, or
  selective multimodal Evidence yet.
