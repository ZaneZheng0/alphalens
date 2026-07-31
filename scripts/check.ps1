$ErrorActionPreference = "Stop"

Write-Host "== Frontend checks ==" -ForegroundColor Cyan
pnpm lint
pnpm typecheck
pnpm test
pnpm build

Write-Host "== Python checks ==" -ForegroundColor Cyan
uv run ruff check .
uv run pyright
uv run pytest

Write-Host "== Docker Compose validation ==" -ForegroundColor Cyan
docker compose config --quiet

Write-Host "All executable repository checks passed." -ForegroundColor Green
