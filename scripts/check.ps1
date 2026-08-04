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

Write-Host "== Frozen artifact checks ==" -ForegroundColor Cyan
uv run python scripts/validate_m7_temporal_foundation.py
uv run python scripts/validate_m10_hybrid_retrieval.py
uv run python scripts/validate_m11_reranker_selection.py
uv run python scripts/validate_m12_controlled_retrieval.py
uv run python scripts/validate_m13_temporal_asof.py
uv run python scripts/validate_m14_single_agent.py
uv run python scripts/validate_m15_answer_validation.py

Write-Host "== Docker Compose validation ==" -ForegroundColor Cyan
docker compose config --quiet

Write-Host "All executable repository checks passed." -ForegroundColor Green
