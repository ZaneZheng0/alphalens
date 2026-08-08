# M22 Unified Eval, Security, Performance, and Observability

- Status: Accepted on 2026-08-08
- Planned: 2026-08-05
- Parent roadmap: `docs/plans/PROJECT-COMPLETION-ROADMAP.md`
- Required upstream: accepted M21 corpus, Dataset, market labels, vectors, and Alias

## Objective

Turn the independent M6-M21 acceptance artifacts into one auditable quality
and engineering gate without converting local measurements into production
claims.

~~~text
frozen artifacts + final index + durable task runtime
→ unified run identity
→ quality and abstention metrics by split/category
→ explicit ablations and Bad Cases
→ measured latency/recovery/security probes
→ admin-only Eval workspace and immutable JSON Trace
~~~

Identity policy follows ADR-0027: frozen retrieval reports retain their
one-time execution Git SHA, while Unified/Performance/Security share the later
clean release-execution SHA and bind retrieval through canonical report
fingerprints. The atomic Final report is the sole per-Case retrieval source;
Acceptance is threshold and split-isolation evidence, not a second disjoint
Case set.

## Workstreams

### A. Unified quality report

- bind parser, chunk, corpus, Dataset, market, embedding, index, retrieval,
  reranker, answer, correction, Agent, and multimodal identities;
- run the 20 development Smoke Cases for every code change;
- run held-out and adversarial Cases for milestone acceptance;
- execute the sealed final holdback exactly once after policies and thresholds
  are frozen;
- report retrieval, temporal, Agent, answer/citation, multimodal, abstention,
  and security metrics independently rather than as one opaque average;
- retain expected/actual Evidence, ranking, answer status, validation, timing,
  and failure codes for every Case.

### B. Ablation and Bad Case workflow

- interactive comparator for BM25, Dense, RRF, and the rejected rerankers;
- explicit context comparison for Child-only versus Parent/neighbor expansion;
- frozen cards for chunking, embedding, answer-provider, and multimodal routing
  experiments with scope labels where a direct final-corpus comparison is not
  available;
- filter Bad Cases by split, category, company, language, route, and failure;
- show expected Evidence, actual Evidence, answer/abstention, Trace, and
  immutable run identity;
- persist bounded human notes and resolution status in PostgreSQL.

### C. Performance and recovery evidence

- measure request creation, route, retrieval, market calculation, completed
  text task, citation jump, and selected visual path;
- publish P50/P95, sample count, concurrency, machine/runtime identity, and
  measurement method;
- probe concurrent task admission, cancellation, dual-Worker exclusion,
  lease recovery, API restart, SSE resume, and index publication/update;
- record token counts and provider cost as measured zero/non-zero values with
  provider and pricing-version identity; never infer a paid-model cost when no
  model was called.

### D. Security boundary

- local Guest/Admin session boundary for Debug, Eval, Bad Case notes, and
  operations;
- constant-time admin-secret verification, signed HttpOnly session cookie,
  SameSite policy, expiry, and double-submit CSRF protection;
- bounded request body, rate limit, and research-task admission controls with
  `Retry-After` and Trace ID;
- keep model/document text as untrusted data, render no executable HTML, and
  prove Markdown/HTML sanitization behavior;
- execute direct and indirect prompt-injection, secret-exfiltration, arbitrary
  SQL/code/network, path traversal, citation-forgery, and log-redaction Cases;
- keep all production approval flags false if any security gate fails.

### E. Trace and frontend

- one immutable JSON Trace per Eval run containing Git SHA, Config and artifact
  fingerprints, route/tool/retrieval/validation events, timings, token/cost,
  and redacted errors;
- `/eval` admin workspace with run identity, quality rails, latency chart,
  ablation comparator, Bad Case inspector, security ledger, and capability
  boundary;
- Guest UX explains why Debug/Eval data is locked without leaking protected
  content;
- desktop and 390px browser acceptance with no page-level overflow or console
  errors.

## Acceptance

1. every displayed metric is reproducible from a committed immutable report;
2. Smoke, held-out, adversarial, and final results are visibly separated;
3. final holdback IDs appear in no tuning or Smoke input;
4. Bad Case expected/actual Evidence and notes round-trip through PostgreSQL;
5. no rejected reranker or disabled model is presented as enabled;
6. performance reports contain real samples, P50/P95, scope, machine identity,
   and no SLA claim;
7. cancellation, lease recovery, SSE resume, and concurrent admission probes
   pass from the running Compose stack;
8. Guest requests cannot read or mutate protected Eval/operations state;
9. Admin mutations fail without a valid CSRF token and rate limits return 429
   with bounded retry metadata;
10. security Cases pass with no credential, command, raw HTML execution,
    forged Citation, or unredacted secret output;
11. all M7/M9-M21 validators and repository quality gates remain green.

## Expected verification

~~~powershell
uv run python scripts/build_m22_unified_eval.py --write
uv run python scripts/run_m22_performance_acceptance.py --write
uv run python scripts/run_m22_security_acceptance.py --write
uv run python scripts/validate_m22_unified_acceptance.py

pnpm lint
pnpm typecheck
pnpm test
pnpm build

uv run ruff check .
uv run pyright
uv run pytest
docker compose config --quiet
~~~

## Non-claims

- local P50/P95 values are not a cloud or production SLA;
- an in-memory single-node rate limiter is not distributed abuse protection;
- local Admin sessions are not enterprise IAM;
- deterministic/offline providers do not establish paid-model quality or cost;
- final acceptance does not turn financial research output into investment
  advice.

## Current accepted retrieval evidence

On 2026-08-08, the frozen metadata-profiled retrieval policy passed clean
Smoke, 144-Case Acceptance, and the one-time 159-Case Final run. Final-test RRF
Recall@10 was `0.966667`, overall `0.952830`, with zero RRF Zero-Hit Cases and
zero Hard-Negative outranks. The stored reports passed
`scripts/validate_m22_final_retrieval.py`.

## Accepted unified release evidence

On 2026-08-08, Unified Eval covered all 200 Cases with 190 PASS and 10 retained
Bad Cases. All seven latency measurements, seven recovery probes, and 14
security Cases passed. The protected API returned the expected Guest denial,
Admin-ready summaries, and PostgreSQL Bad Case note round-trip.
`scripts/validate_m22_unified_acceptance.py` returned
`M22_UNIFIED_ACCEPTANCE_VALID`. See
`docs/eval/M22-unified-acceptance.md` for exact identities and measured values.
