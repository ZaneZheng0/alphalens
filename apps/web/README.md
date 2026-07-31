# AlphaLens Web

React/Vite frontend for the AlphaLens Research Workbench.

M0 contains:

- React Router Data Mode bootstrap;
- TanStack Query provider;
- generated OpenAPI client wiring;
- API health indicator;
- Vitest and Testing Library;
- ESLint and TypeScript checks;
- production Nginx image.

M0 does not contain research, retrieval, PDF, chart, SSE, or Agent product functionality.

## Commands

From the repository root:

```powershell
pnpm dev:web
pnpm --filter @alphalens/web lint
pnpm --filter @alphalens/web typecheck
pnpm --filter @alphalens/web test
pnpm --filter @alphalens/web build
```
