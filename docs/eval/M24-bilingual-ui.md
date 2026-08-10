# M24 bilingual UI acceptance

- Milestone: M24 Bilingual Product Clarity
- Status: Accepted local UI gate
- Executed on: 2026-08-09
- Runtime: local Docker Compose Web/API
- Route: `/research`
- Viewports: `1440 × 900` and `390 × 844`

## Browser observations

| Observation | Result |
|---|---|
| Chinese desktop first viewport | `Start research` fully visible; quick-start visible |
| Desktop page width | `scrollWidth=1425`, `clientWidth=1425` |
| English desktop | English sample query rendered; unintended visible Han text count `0` |
| English desktop overflow | `false` |
| Mobile first viewport | product thesis, quick-start, corpus proof, modes, and question entry visible |
| Mobile page width | `scrollWidth=375`, `clientWidth=375` |
| Mobile quick-start | active element became `#agent-query` |
| Research mode tabs | Guided, Retrieval, and Audit each reached `aria-selected=true` |
| Scope disclosure | Company control visible after expansion |
| Browser console | no errors observed |

Measured desktop positions at `1440 × 900`:

```text
quick-start bottom = 342.95
question composer top = 571.70
scope summary bottom = 806.30
Start research bottom = 856.30
```

Measured mobile behavior at `390 × 844`:

```text
quick-start bottom = 403.05
horizontal_overflow = false
quick-start focus target = agent-query
focused query top/bottom = 717.95 / 809.95
```

The final `Start research` button is below the initial mobile viewport because
the page keeps the question composer and sample controls ahead of execution.
The visible quick-start control focuses the composer without requiring the user
to discover the lower form manually.

## Automated checks

Targeted M24 regression:

```text
4 test files / 22 tests passed
frontend lint passed
frontend typecheck passed
```

Full repository gate:

```text
pnpm lint: PASS
pnpm typecheck: PASS
pnpm test: 23 files / 81 tests PASS
pnpm build: PASS; 709 modules transformed
uv run ruff check .: PASS
uv run pyright: 0 errors / 0 warnings
uv run pytest: 407 tests PASS
docker compose config --quiet: PASS
```

Vite retained its existing non-blocking large-chunk advisory. Pytest retained
one third-party Starlette TestClient deprecation warning.

## Non-claims

- this is local responsive browser evidence, not a full cross-browser matrix;
- no new retrieval, answer-model, VLM, reranker, or production capability was
  introduced;
- the existing large-chunk Vite advisory remains non-blocking;
- accepted M21-M23 artifacts and report identities were not changed.
