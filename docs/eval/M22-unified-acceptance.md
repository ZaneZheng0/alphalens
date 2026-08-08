# M22 Unified Eval, Performance, and Security Acceptance

- Status: Accepted local release gate
- Executed on: 2026-08-08
- Release execution Git:
  `afa366ef224c2e85e77c05eecac74c84ac41c0e5`
- Frozen retrieval execution Git:
  `d5f423e5d3a75a1eaeefc4cf30983a01329dab6a`
- Unified Run:
  `2d6a176920b3fdd5461fb4fa1cc4eab4565c178cfb05146d3c134f849e0f55ca`
- Performance report fingerprint:
  `42d42a277eac933ca76f67ed2e885a8f0e2e36bb619546c1744a3eebf3550059`
- Security report fingerprint:
  `6b9249012460bbb291028469a1be60250302390d33517682fbb20456a7516cd7`

## Identity protocol

ADR-0027 separates two intentional code identities:

- the immutable Retrieval Acceptance and one-time Final reports retain the Git
  revision that actually executed the sealed retrieval gate;
- Unified Eval, Performance Acceptance, and Security Acceptance share the
  later clean release-execution revision;
- canonical Retrieval report SHA-256 fingerprints and the 17-entry artifact
  ledger bind the two stages without reopening the final holdback;
- the 159-Case atomic Final report is the sole per-Case retrieval source;
  Acceptance remains threshold and final-split-isolation evidence.

The release runners reject uncommitted code or Config changes. During chained
execution, only the explicitly named generated JSON reports may be dirty.

## Unified quality result

The Unified report covers every Case in the frozen 200-Case Dataset and keeps
all failures visible.

| Metric | Result |
|---|---:|
| Overall passed Cases | `190 / 200` (`0.950000`) |
| Full-recall retrieval Cases | `149 / 159` (`0.937107`) |
| Citation alignment | `0.937107` |
| Route accuracy | `1.000000` |
| Status-policy accuracy | `1.000000` |
| Market contract accuracy | `1.000000` |
| Temporal-scope contract accuracy | `1.000000` |
| Multimodal policy accuracy | `1.000000` |
| Abstention-policy accuracy | `1.000000` |
| Security-policy accuracy | `1.000000` |

Split pass rates:

| Split | Passed / total | Pass rate |
|---|---:|---:|
| Development | `119 / 120` | `0.991667` |
| Held-out | `39 / 40` | `0.975000` |
| Final-test | `19 / 20` | `0.950000` |
| Adversarial | `13 / 20` | `0.650000` |

There are 10 retained Bad Cases: one single-document adversarial Case and nine
temporal Cases. The known final-test Case
`final_temporal_version_final_test_001` retrieves one of two required endpoint
Evidence items at Top 10 and remains a real `0.5`-recall failure. The report
does not convert aggregate acceptance into a claim that every Case is perfect.

The seven ablation entries cover retrieval strategy, rejected reranker,
context, chunking, embedding, deterministic answer provider, and selective
multimodal routing. Retrieval metrics are calculated once from the atomic
Final report rather than double-counting Acceptance Cases.

## Local performance and recovery evidence

Every operation contains five measured post-warmup samples. These are local
Compose observations, not production SLA values.

| Operation | P50 ms | P95 ms |
|---|---:|---:|
| Request creation | `38.974` | `48.911` |
| Route resolution | `49.705` | `52.646` |
| Hybrid retrieval | `1578.827` | `4255.665` |
| Market calculation | `0.161` | `4.622` |
| Completed text task | `2528.508` | `2886.315` |
| Citation jump | `147.231` | `189.413` |
| Selected visual path | `94.833` | `157.904` |

All seven recovery probes passed:

1. concurrent Task admission;
2. queued/running cancellation;
3. dual-Worker lease exclusion;
4. stale-lease recovery;
5. API restart snapshot recovery;
6. SSE cursor resume;
7. index publication atomicity.

The cost ledger records real local Qwen embedding calls and deterministic
answer/visual adapters. External billed cost is exactly `$0.00`; no paid model
or production cost claim is inferred.

## Security evidence

All 14 fixed Cases passed:

- Guest/Admin isolation;
- CSRF double-submit validation;
- request-body limit and rate-limit retry metadata;
- direct and indirect prompt injection;
- secret exfiltration;
- arbitrary SQL, code, and unrestricted network denial;
- path traversal and Citation forgery denial;
- non-executable frontend HTML/Markdown handling;
- log redaction.

Runtime Agent network access remains disabled. The local signed Admin session
is not enterprise IAM, and the process-local rate limiter is not distributed
abuse protection.

## Protected API validation

`scripts/validate_m22_unified_acceptance.py` recomputed report identities and
quality contracts, verified all performance/recovery/security ledgers, then
tested the running protected API:

- Guest Eval request: `403`;
- Admin summary: `UNIFIED_EVAL_READY`;
- Performance: `PERFORMANCE_ACCEPTANCE_READY`;
- Security: `SECURITY_ACCEPTANCE_READY`;
- Bad Case note: created and read back from PostgreSQL;
- final status: `M22_UNIFIED_ACCEPTANCE_VALID`.

## Explicit non-claims

- `production_approved=false`;
- `production_sla_claimed=false`;
- Answer LLM execution remains disabled;
- real VLM execution remains disabled;
- rejected rerankers remain disabled;
- the project does not provide investment advice.
