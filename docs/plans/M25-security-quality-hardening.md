# M25 security and quality hardening

## Objective

Harden the completed AlphaLens prototype without expanding the RAG product
scope. This milestone focuses on dependency security, public repository
hygiene, frontend delivery quality, local runtime safety, and deterministic
verification.

## Approved scope

1. Upgrade PDF.js to a patched release, keep its API and module Worker on the
   same pinned package version, and verify the v6 browser path under CSP. The
   removed legacy `isEvalSupported` load option is not reintroduced.
2. Add static-site security headers and bind Docker Compose host ports to the
   loopback interface by default.
3. Upgrade GitHub Actions away from deprecated Node.js runtimes, add bounded
   workflow concurrency/timeouts, and configure Dependabot.
4. Add public security/contribution templates without choosing a software
   license on the user's behalf.
5. Remove unused screenshots and replace presentation-oriented wording with
   a neutral engineering case study.
6. Mark immutable generated reports and generated API contracts for GitHub
   diff presentation.
7. Add route-level frontend code splitting, complete the visible bilingual
   shell across all routes, and improve mobile touch targets.
8. Make API readiness dependency-aware and reclaim expired in-memory
   rate-limit keys.
9. Add a small browser smoke suite if it can remain deterministic and avoid
   live-model or private-data requirements.

## Non-goals

- No GraphRAG, multi-agent orchestration, new model provider, or real Answer
  LLM/VLM execution.
- No changes to frozen Gold labels, final holdback results, or accepted
  retrieval metrics.
- No production SLA, production approval, Kubernetes, or microservices claim.
- No software license is added without an explicit license choice.
- No secrets, local `.env`, private PDFs, or ignored `data/raw` artifacts are
  committed.

## Verification

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
docker compose config --quiet
```

Additional checks:

- `pnpm audit --prod --registry=https://registry.npmjs.org/`
- route bundle before/after comparison;
- desktop and 390 px browser smoke with no page-level overflow;
- English-mode visible-text audit for all six routes;
- readiness failure-path tests;
- rate-limit stale-key reclamation test.
