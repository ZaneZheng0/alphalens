# AlphaLens Agent Instructions

## Source of truth

- Product and technical scope: `docs/product/AlphaLens-PRD.md`.
- Current implementation status: `docs/STATUS.md`.
- Architecture decisions: `docs/adr/`.
- The PRD describes approved scope, not necessarily completed functionality.
- README, release notes, and public project summaries must only claim features and metrics that exist and have been verified.

## Fixed architecture

- Frontend: React, TypeScript, Vite, React Router, TanStack Query, Zustand, PDF.js, ECharts.
- Backend: Python, FastAPI, Pydantic.
- Worker: independent Python process.
- Data: PostgreSQL, Elasticsearch, MinIO; Redis is P1 only.
- Repository: pnpm workspace plus uv workspace.
- Deployment: Docker Compose for M0/P0.
- Architecture: modular monolith plus an independent worker.

## Explicit non-goals

- Do not add GraphRAG, multi-agent orchestration, Deep Research, long-term memory, Kubernetes, or microservices.
- Do not add arbitrary SQL, Python, shell, browser, or network-execution tools.
- Do not implement RAG business functionality during M0 bootstrap.
- Do not add a Node.js BFF or Next.js application.

## Working agreement

1. Inspect related code, tests, configuration, and documentation before editing.
2. Use a plan for changes that span multiple modules or alter shared contracts.
3. Keep each change scoped to one coherent outcome.
4. Do not add a production dependency outside the approved PRD stack without user confirmation.
5. Do not change public schemas, database migrations, model providers, or Gold Dataset labels silently.
6. Prefer deterministic code for dates, calculations, validation, identifiers, and version resolution.
7. Keep provider-specific behavior behind adapters.
8. Never commit credentials, tokens, downloaded private data, model responses containing secrets, or local environment files.
9. Use UTF-8 and preserve Chinese documentation correctly.
10. Do not report a command as passing unless it was actually run successfully.
11. Public Git branches must use conventional prefixes such as `feature/`,
    `fix/`, `docs/`, `chore/`, or `release/`; avoid tool- or vendor-specific prefixes.

## Repository layout

```text
apps/web                              React/Vite application
services/api                          FastAPI service
services/worker                       Background worker
packages/python/alphalens-core        Shared Python domain package
packages/python/alphalens-eval        Evaluation package
packages/typescript/api-client        Generated/typed API client package
configs                               Versioned runtime configuration
data/manifests                        Public-data ingestion manifests
docs/adr                              Architecture decision records
docs/plans                            Execution plans for large tasks
docs/eval                             Evaluation reports and experiment logs
infra/docker                          Docker support files
prompts                               Versioned prompt templates
scripts                               Repository automation
```

## Required verification

Run the narrowest relevant checks during development and the full suite before completing a milestone:

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
uv run ruff check .
uv run pyright
uv run pytest
docker compose config
```

If a check cannot run, report the exact command, error, and blocking dependency.

## Definition of done

- The requested behavior and failure paths are implemented.
- Relevant tests exist and pass.
- Lint and type checks pass.
- Shared contract changes are reflected in producers, consumers, and tests.
- Configuration changes are versioned and documented.
- `docs/STATUS.md` is updated when a milestone or capability changes.
- An ADR is added or updated for a meaningful architecture decision.
- No unrelated generated files or secrets are included.

## Code review rules

- Flag unsupported claims, fabricated metrics, and unverified model behavior.
- Flag model-generated URLs, page numbers, citation IDs, dates, or calculations that bypass server validation.
- Flag unsafe SQL, arbitrary code execution, unrestricted network access, or path traversal.
- Flag background jobs that are not idempotent or have unbounded retries.
- Flag SSE reducers that are not idempotent by task and sequence.
- Flag frontend components that parse untrusted model Markdown into executable HTML.
- Flag tests that require paid live-model calls without an explicit opt-in environment variable.
