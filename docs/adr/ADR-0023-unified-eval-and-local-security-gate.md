# ADR-0023: Unified evaluation and local security gate

- Status: Accepted
- Date: 2026-08-06
- Decision owners: AlphaLens project
- Related plan: `docs/plans/M22-unified-eval-security-performance.md`

## Context

M6-M21 produce separate retrieval, temporal, Agent, answer, correction,
multimodal, corpus, market, embedding, and index artifacts. Reading those files
independently is useful during development, but it does not prove that one
release used the same Git revision, immutable inputs, split policy, thresholds,
and disabled-capability boundaries throughout.

The final project also needs protected Eval and operations workspaces. The
target is a local technical review/demo deployment, not enterprise identity or
distributed abuse protection, so adding a full external IAM platform would
expand scope without improving the core RAG evidence.

## Decision

1. Build one canonical Unified Eval report that binds the accepted parser,
   chunk, corpus, Dataset, market, embedding, index, retrieval, reranker,
   answer, correction, Agent, and multimodal identities.
2. Keep development Smoke, held-out, adversarial, and sealed final-test results
   visibly separate.
3. Execute the final holdback exactly once, only after retrieval thresholds and
   policies are frozen and the worktree is clean.
4. Preserve per-Case expected/actual Evidence, validation status, timing, and
   failure codes instead of exposing only aggregate scores.
5. Record chunking, retrieval, embedding, reranker, context, answer-provider,
   and multimodal-routing ablations with explicit scope labels.
6. Add a local Guest/Admin boundary using constant-time password verification,
   a signed HttpOnly cookie, expiry, SameSite policy, and double-submit CSRF.
7. Protect Debug, Eval, Bad Case notes, and document operations. Guest users
   receive no protected payload, and every Admin mutation requires CSRF.
8. Add bounded request-size, rate-limit, task-admission, prompt-injection,
   arbitrary-tool, path, Citation, frontend-HTML, and log-redaction probes.
9. Publish local P50/P95 and recovery measurements with machine identity,
   sample count, method, and explicit non-SLA labels.
10. Keep real Answer LLM, real VLM, external paid-model cost claims, and
    production approval disabled unless a separate gate is later accepted.

## Consequences

### Positive

- every displayed quality metric is traceable to one immutable run identity;
- final-test leakage is rejected structurally rather than by convention;
- Bad Cases become inspectable and annotatable without mutating frozen labels;
- security and recovery boundaries are executable acceptance evidence;
- the frontend can explain rejected rerankers and disabled models honestly.

### Negative

- local session and rate-limit state remain single-node;
- the final holdback cannot be rerun casually after a failed product decision;
- unified reports are larger and require stronger canonical-byte validation;
- local timing results cannot be generalized to cloud throughput or SLA.

### Operational impact

- performance acceptance must run before security acceptance because the
  security suite intentionally consumes the Guest rate bucket;
- the Admin password and signing key must be supplied through ignored local
  environment configuration;
- any change to thresholds after final execution requires a new report version,
  not mutation of the accepted report.

## Revisit when

- AlphaLens is deployed to multiple nodes and needs shared sessions/rate limits;
- enterprise SSO, role hierarchy, or audited user provisioning becomes a real
  product requirement;
- a paid Answer Model or real VLM is evaluated through a separately frozen gate;
- a new final Dataset version is intentionally created with a new holdback.

