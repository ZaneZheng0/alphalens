# M23 final delivery acceptance record

- Milestone: M23 Product Operations and Final Delivery
- Date opened: 2026-08-06
- Plan: `docs/plans/M23-product-operations-and-final-delivery.md`
- Validator: `scripts/validate_m23_final_delivery.py`
- Status: Pending final M21/M22 upstream acceptance and isolated Compose/browser audit

## Scope

M23 closes the product-facing loop around the immutable final corpus:

```text
corpus + Source/Viewer/IR/Chunk/Vector/Index ledgers
→ searchable inventory
→ artifact-derived ingestion status
→ protected typed operations
→ explicit local CLI execution
→ final documentation and technical review evidence
```

## Implemented contracts

### Document inventory

- 123-document inventory is loaded from the final Corpus Manifest;
- search/filter fields are bounded by Pydantic and FastAPI query constraints;
- source, viewer, DocumentIR, ChunkSet, embedding, and index identity are shown
  independently;
- `indexed` is projected from verified artifacts, not a mutable UI flag;
- missing final Manifest/embedding/index artifacts produce an unavailable/partial
  state rather than a fabricated READY state.

### Typed operation boundary

| Action | Execution path | Expected terminal behavior |
|---|---|---|
| `VERIFY_PIPELINE` | bounded API hash/identity verification | `COMPLETED` or stable `FAILED` |
| `REPARSE` | queued PostgreSQL record + fixed local CLI | frozen DocumentIR or drift failure |
| `RECHUNK` | queued PostgreSQL record + fixed local CLI | frozen ChunkSet/counts or drift failure |
| `REEMBED` | queued PostgreSQL record + fixed local CLI | complete selected-Qwen Manifest |
| `REINDEX` | queued PostgreSQL record + fixed local CLI | immutable physical index + atomic Alias |
| `DELETE` | API records refusal | `BLOCKED / immutable_corpus_delete_denied` |

The request model rejects extra fields. No operation field is interpreted as a
command string, SQL fragment, Python source, shell argument, filesystem path,
browser action, or network target.

### CLI executor

`scripts/run_m23_document_operation.py` loads an existing operation ID and
dispatches the enum directly to repository-owned Python services. It refuses
production mode, rejects `VERIFY_PIPELINE`/`DELETE`, uses row-versioned state
transitions, writes stable public failure codes, and never deletes source bytes.

## Acceptance evidence to be committed

| Evidence | File/command | Required assertion |
|---|---|---|
| API unit/integration | `services/api/tests/test_document_operations.py` | Guest/Admin, CSRF, idempotency, delete block, extra-field 422 |
| Executor tests | `services/worker/tests/test_document_operations_executor.py` | deterministic reparse/rechunk and fixed dispatch |
| Operations report | `data/eval/runs/m23-document-operations-acceptance-v1.json` | all six typed actions and live CLI results |
| M23 Validator | `uv run python scripts/validate_m23_final_delivery.py` | upstream identities, live API, OpenAPI, Compose, docs |
| OpenAPI | `uv run python scripts/export_openapi.py; pnpm generate:api-client` twice | byte-stable JSON and TypeScript |
| Browser | `/operations` desktop + 390px | no overflow, no console errors, protected states |
| Empty Compose | isolated project/volumes | migration, health, restart, lease/SSE recovery |

## Non-claims

- local Admin is not enterprise IAM;
- explicit CLI is not a distributed scheduler;
- a successful deterministic rebuild does not approve a new model/parser/index;
- final-source delete is intentionally unsupported;
- local measurements are not a production SLA;
- operation acceptance does not make AlphaLens an investment-advice system.

## Final sign-off fields

These fields are filled only from executed artifacts; placeholders must not be
used in README, public project summaries, or technical-review material.

```text
M21 validator status: ____________________
M22 validator status: ____________________
M23 operations report fingerprint: ________
M23 validator status: ____________________
empty-volume Compose status: _____________
desktop browser status: ___________________
390px browser status: ____________________
console error count: ______________________
OpenAPI double-generation: ________________
submitted Git SHA: ________________________
production_approved: false
real_answer_model_executed: false
real_vlm_executed: false
```

