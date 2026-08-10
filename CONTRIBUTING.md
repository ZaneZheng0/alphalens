# Contributing to AlphaLens

AlphaLens accepts focused changes that preserve its evidence-first and
fail-closed boundaries.

## Before editing

Read:

- `AGENTS.md`;
- `docs/product/AlphaLens-PRD.md`;
- `docs/STATUS.md`;
- relevant decisions under `docs/adr/`.

Use a conventional branch prefix such as `feature/`, `fix/`, `docs/`, or
`chore/`. Keep each pull request scoped to one coherent outcome.

## Local verification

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

Do not report a check as passing unless it was executed successfully.

## Data and model rules

- Do not commit `.env`, credentials, private documents, `data/raw`, or local
  model caches.
- Do not alter frozen Gold labels, final holdback results, or immutable reports
  without an explicitly approved evaluation change.
- Do not add a new model provider or large production dependency silently.
- Do not convert deterministic fixtures into real-model claims.
- Preserve the explicit non-production and non-SLA disclosures.

## Pull requests

Explain the behavior, failure paths, verification commands, and any capability
boundary affected by the change. Update `docs/STATUS.md` when a milestone or
public capability changes.
