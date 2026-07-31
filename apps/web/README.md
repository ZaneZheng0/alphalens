# AlphaLens Web

React/Vite frontend for the AlphaLens Research Workbench.

M1 contains:

- `/research` workbench route;
- TanStack Query provider;
- generated OpenAPI client wiring;
- API health indicator;
- deterministic research task submission;
- structured ResearchAnswer and Claim rendering;
- Zustand-based Citation selection;
- server-resolved Evidence folio;
- explicit Fixture, loading, empty, and error states;
- Vitest and Testing Library;
- ESLint and TypeScript checks;
- production Nginx image.

M1 does not contain retrieval, model calls, PDF.js rendering, charts, SSE, or Agent
product functionality. The only research result is a documented public-filing fixture.

## Commands

From the repository root:

```powershell
pnpm dev:web
pnpm --filter @alphalens/web lint
pnpm --filter @alphalens/web typecheck
pnpm --filter @alphalens/web test
pnpm --filter @alphalens/web build
```
