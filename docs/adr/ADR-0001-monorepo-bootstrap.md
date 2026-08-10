# ADR-0001: Use pnpm and uv workspaces in one repository

- Status: Accepted
- Date: 2026-07-30
- Owners: AlphaLens
- Related PRD sections: 22, 26, 44, 45

## Context

AlphaLens contains a React frontend, FastAPI API, Python worker, shared Python packages, and a generated TypeScript API client. The project needs one reviewable repository without introducing microservice release management during the prototype stage.

## Options considered

### Separate repositories

Clear service isolation, but adds cross-repository contract, CI, versioning, and review overhead.

### One repository with only ad hoc folders

Simple initially, but lacks dependency and command boundaries.

### pnpm workspace plus uv workspace

Keeps frontend and Python package boundaries explicit while preserving one Git history and one CI entry point.

## Decision

Use a single Git repository with:

- pnpm workspace for `apps/web` and TypeScript packages;
- uv workspace for API, worker, core, and eval Python packages;
- Docker Compose for local service orchestration.

## Rationale

This matches the approved PRD architecture, supports generated contracts, enables small cross-stack changes, and avoids production-scale service management.

## Consequences

### Positive

- Shared review and CI.
- Reproducible lockfiles.
- Clear package boundaries.
- Easier end-to-end development.

### Negative

- Root tooling must coordinate two package managers.
- Docker builds need the repository root as context.
- Cross-language contract generation must be checked for drift.

## Revisit when

Reconsider only if independent service release cadence, access control, or deployment ownership becomes a demonstrated requirement.
