# ADR-0030: Dependency-aware readiness and local browser security boundaries

- Status: Accepted
- Date: 2026-08-10
- Owners: AlphaLens project
- Related plan: `docs/plans/M25-security-quality-hardening.md`
- Related PRD sections: runtime deployment, security boundary, document viewer

## Context

AlphaLens is a local prototype composed of a React/Vite web application, a
FastAPI API, a worker, PostgreSQL, Elasticsearch, and an object store. A
process-level liveness response is useful for process supervision, but it is
not sufficient to tell the browser or Docker Compose that the API can serve
document and evidence requests. The local deployment also needs a safe default
when ports are exposed on a developer workstation, and the static web server
must constrain browser capabilities without breaking the PDF.js module worker.

The project deliberately does not claim distributed security, enterprise IAM,
or a production SLA. The decision must therefore improve failure visibility
and local safety without adding a service mesh, a new gateway, or a large
runtime dependency.

## Options considered

### A. Keep liveness-only health and bind all ports broadly

This is the smallest configuration, but it allows a running process to appear
healthy while PostgreSQL, Elasticsearch, or the object store is unavailable.
Broad host bindings also expose a local prototype to the developer's network
by default.

### B. Add dependency-aware readiness and loopback-only defaults

Keep `/health/live` process-only, add `/health/ready` probes for the required
local dependencies, return `503` when the probe fails, and bind Compose ports
to `127.0.0.1` unless the operator explicitly overrides the port mapping.

### C. Add a dedicated health service and production gateway

This could provide richer orchestration and policy enforcement, but would add
new deployment components and imply a production operating model outside the
approved prototype boundary.

## Decision

Select Option B.

1. `/api/v1/health/live` remains a process/liveness check and does not touch
   external dependencies.
2. `/api/v1/health/ready` uses an injectable, bounded probe that checks:
   - PostgreSQL with `SELECT 1`;
   - Elasticsearch with a single ping and no retries;
   - MinIO bucket existence, or the configured local object-store directory.
3. Readiness fails closed with HTTP `503` and a stable `not_ready` response;
   connection details are not returned to clients.
4. Docker Compose host ports bind to loopback by default. An operator may
   override the published port through the existing environment variables,
   but no new public exposure is enabled by the repository defaults.
5. The static Nginx surface sends CSP, COOP, CORP, Referrer, Permissions,
   content-type, and frame-embedding protections. The CSP explicitly permits
   the same-origin ES-module PDF.js worker and `blob:` workers required by the
   browser adapter.
6. PDF.js API and worker assets are supplied from the same pinned
   `pdfjs-dist` dependency. A long-lived Vite development process must be
   restarted after a dependency upgrade so its optimized dependency cache is
   rebuilt.

## Rationale

- readiness communicates the dependency state that the application actually
  needs, while liveness remains cheap and suitable for process checks;
- dependency failures are observable without leaking credentials, endpoints,
  or stack traces;
- loopback-only publication is the least surprising safe default for a local
  prototype;
- the security headers protect the static shell while preserving the intended
  PDF.js rendering path;
- explicit dependency pinning and the browser smoke check prevent a subtle
  main-thread/Worker version mismatch from being mistaken for a document or
  BBox data failure;
- all decisions stay within the fixed React/Vite, FastAPI, Docker Compose, and
  existing storage stack.

## Consequences

### Positive

- Compose and local operators can distinguish process-up from dependency-ready.
- A failed dependency produces a deterministic, testable failure path.
- Local services are not network-exposed by default.
- PDF citation rendering remains compatible with the static security policy.
- The boundary is documented without claiming production-grade guarantees.

### Negative

- Readiness can be false while the process is healthy, so local startup scripts
  must wait for the correct endpoint.
- The in-memory request guard and loopback binding are single-node local
  controls, not distributed protection.
- A dependency upgrade may require restarting a long-lived Vite dev server.
- PDF rendering remains CPU- and document-dependent; this ADR does not set a
  latency target.

### Operational impact

- Keep readiness probes injectable in tests and avoid live paid model calls.
- Verify `docker compose config --quiet` after port or header changes.
- Run the browser citation smoke check after changing `pdfjs-dist`, its worker
  URL, Nginx MIME rules, or the PDF adapter.
- Do not expose private PDFs, `.env` files, credentials, or downloaded raw data
  as part of the readiness or browser checks.

## Revisit when

- AlphaLens moves beyond a local single-node prototype;
- an orchestrator requires separate startup, readiness, and shutdown probes;
- enterprise identity, TLS termination, or a distributed rate limiter is
  explicitly approved;
- PDF rendering becomes a measured product bottleneck with a reproducible
  performance target.
