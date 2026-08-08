# M23 final delivery acceptance record

- Milestone: M23 Product Operations and Final Delivery
- Status: Accepted local final-delivery gate
- Executed on: 2026-08-08
- M23 release-execution Git:
  `4466c66af6132ebb084ab3e23a336a2b34685715`
- M22 release-execution Git:
  `afa366ef224c2e85e77c05eecac74c84ac41c0e5`
- Frozen retrieval execution Git:
  `d5f423e5d3a75a1eaeefc4cf30983a01329dab6a`
- Plan: `docs/plans/M23-product-operations-and-final-delivery.md`
- Validator: `scripts/validate_m23_final_delivery.py`

## Scope closed by M23

M23 closes the product-facing loop around the immutable final corpus:

```text
corpus + Source/Viewer/IR/Chunk/Vector/Index ledgers
→ searchable 123-document inventory
→ artifact-derived ingestion status
→ protected typed operations
→ explicit local CLI execution
→ empty-volume and restart evidence
→ desktop/390px browser evidence
→ final documentation and requirement audit
```

The accepted deployment remains a local single-node Docker Compose prototype.
M23 does not change `production_approved=false`.

## Execution identity chain

The release intentionally contains three auditable execution identities:

| Stage | Execution Git | Binding evidence |
|---|---|---|
| Frozen Retrieval Acceptance and one-time Final | `d5f423e5…dab6a` | Acceptance Run `97b7d479…3f61c`; Final Run `80c3e59f…234ea` |
| Unified Eval, Performance, Security | `afa366ef…1c0e5` | Unified Run `2d6a1769…f55ca`; canonical report fingerprints |
| Operations, empty-volume Compose, browser | `4466c66a…715` | all three M23 reports carry the same Git SHA |

ADR-0027 and ADR-0028 define this split. The final evidence-publication commit is
the repository commit containing these reports and documents; it does not rewrite
the historical execution SHA embedded in an accepted report.

## Accepted document operations

The canonical Operations report is
`data/eval/runs/m23-document-operations-acceptance-v1.json` with fingerprint:

```text
8d68b31a8737caacc700fd92ff7160060736ce6a135b6696999c90ad7c691a02
```

| Action | Execution | Terminal result | Artifact result |
|---|---|---|---|
| `VERIFY_PIPELINE` | bounded API verification | `COMPLETED` | complete pipeline verified |
| `REPARSE` | explicit fixed CLI | `COMPLETED` | DocumentIR `VERIFIED` |
| `RECHUNK` | explicit fixed CLI | `COMPLETED` | ChunkSet `VERIFIED` |
| `REEMBED` | explicit fixed CLI | `COMPLETED` | Manifest `PUBLISHED` |
| `REINDEX` | explicit fixed CLI | `COMPLETED` | immutable index/Alias `PUBLISHED` |
| `DELETE` | refusal recorded by API | `BLOCKED` | `immutable_corpus_delete_denied` |

Additional boundary observations:

- inventory count: `123`;
- Guest operations read: HTTP `403`;
- mutation without CSRF: HTTP `403`;
- arbitrary extra request field: HTTP `422`;
- every operation idempotency check passed;
- `arbitrary_execution_enabled=false`;
- `runtime_network_access=false`;
- no source bytes were deleted.

## Empty-volume Compose acceptance

The canonical report is
`data/eval/runs/m23-empty-compose-acceptance-v1.json` with SHA-256:

```text
2dc26b8e075ef82e0b8c24aa6e0381f7e9ac8327db8d0048398bb1108e422915
```

The isolated project `alphalens-final-empty-acceptance` proved:

- migration exited with `EXITED_0`;
- API readiness succeeded before restart;
- a durable Task existed as `QUEUED` before restart;
- API and Worker were restarted;
- API readiness succeeded after restart;
- the Task reached terminal `PARTIAL`, which is a valid terminal state in the
  frozen Agent Task contract.

This run uses separate ports and volumes. It is cold-start/restart evidence, not
a production deployment or SLA.

## Browser acceptance

The canonical report is
`data/eval/runs/m23-browser-acceptance-v1.json` with SHA-256:

```text
beb5bcfebbafaa0922dd7057a6fb27dcfd41a149e6723f608f6267f2a2ca0bd1
```

Fourteen real observations cover every final route at both `1280 × 900` and
`390 × 844`:

- `/research`;
- one durable `/tasks/{task_id}` route;
- `/corrections`;
- `/multimodal`;
- `/foundation`;
- `/eval`;
- `/operations`.

For all 14 observations:

```text
horizontal_overflow=false
console_error_count=0
api_connected=true
```

The result is local Chromium-compatible browser evidence. It is not a complete
matrix for every Chrome/Edge version or production network condition.

## Contract and validator acceptance

Two consecutive OpenAPI/TypeScript generations were byte-identical:

| Artifact | SHA-256 |
|---|---|
| OpenAPI JSON | `08486b7d710f2c74e98d4e5e21caf8457857fd68c4f317e002ebf0fbc7d8c8db` |
| generated TypeScript schema | `e31229576c0d46487a5cf068afcaedcd5f86582ae83ff976fad37cda1e93efb6` |

Read-only validators returned:

```text
M21_FINAL_FOUNDATION_VALID
M22_FINAL_RETRIEVAL_VALID
M22_UNIFIED_ACCEPTANCE_VALID
M23_FINAL_DELIVERY_VALID
```

`M23_FINAL_DELIVERY_VALID` additionally verified the live protected API,
complete artifact ledger for the selected document, six accepted operation
records, Compose configuration, delivery files, report identities, browser
coverage, and `production_approved=false`.

## Repository quality gates

The complete repository gate passed with the final reports and delivery files
present:

| Command | Result |
|---|---|
| `pnpm lint` | PASS |
| `pnpm typecheck` | PASS |
| `pnpm test` | 22 files / 79 tests PASS |
| `pnpm build` | PASS; 706 modules transformed |
| `uv run ruff check .` | PASS |
| `uv run pyright` | 0 errors / 0 warnings |
| `uv run pytest` | 407 tests PASS |
| `docker compose config --quiet` | PASS |

Vite emitted its non-blocking `>500 kB` chunk-size warning, and Pytest emitted
one third-party Starlette `TestClient` deprecation warning. Both are retained as
maintenance observations; neither is represented as a failed product gate.

## Final product result

Within the documented public-data/local-deployment boundary, AlphaLens now has:

- 11 companies, 3 industries, 123 immutable documents, and 31 event chains;
- 21,160 Parent units and 58,269 Child units;
- a 200-Case company/event-chain-isolated Dataset;
- accepted BM25 + selected-Qwen Dense + application RRF retrieval;
- a one-time sealed Final result with RRF Recall@10 `0.966667` on 15 eligible
  final-test retrieval Cases and zero RRF Zero-Hit Cases;
- a 200-Case Unified result of `190 / 200` PASS, with all 10 Bad Cases retained;
- seven local latency measurements, seven recovery probes, and 14 security Cases;
- accepted correction-aware Temporal RAG, bounded Agentic RAG, and selective
  multimodal Evidence paths;
- protected Eval and document-operations product surfaces.

The known final temporal Case
`final_temporal_version_final_test_001` remains visible at Recall@10 `0.5`.
The local Hybrid Retrieval P95 is `4255.665 ms`, above the PRD's initial
`800 ms` development target; it is a disclosed optimization gap, not a passed
SLA claim.

## Read-only reproduction

The sealed Final Holdback must not be executed again. Validate the committed
evidence with:

```powershell
uv run python scripts/validate_m21_final_foundation.py
uv run python scripts/validate_m22_final_retrieval.py
uv run python scripts/build_m22_unified_eval.py
uv run python scripts/run_m22_performance_acceptance.py
uv run python scripts/run_m22_security_acceptance.py
uv run python scripts/validate_m22_unified_acceptance.py
uv run python scripts/write_m23_browser_acceptance.py
uv run python scripts/validate_m23_final_delivery.py
```

## Final non-claims

```text
production_approved=false
production_sla_claimed=false
reranker_enabled=false
real_answer_model_executed=false
real_vlm_executed=false
runtime_agent_network_access=false
```

- local Admin is not enterprise IAM;
- the fixed operation CLI is not a distributed scheduler;
- the project is not an internal-company or production platform claim;
- committed market snapshots are not a live feed;
- generated Dataset expansion is source-verified but not entirely manually
  labelled;
- the result is not investment advice and does not claim perfect hallucination
  prevention.
