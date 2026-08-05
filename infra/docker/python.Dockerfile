FROM ghcr.io/astral-sh/uv:0.11.26 AS uv

FROM python:3.13-slim

COPY --from=uv /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
COPY packages/python ./packages/python
COPY services/api ./services/api
COPY services/worker ./services/worker
COPY configs ./configs
COPY infra/postgres ./infra/postgres
COPY data/manifests ./data/manifests
COPY data/corpora ./data/corpora
COPY data/eval ./data/eval
COPY data/market ./data/market

RUN uv sync --all-packages --frozen --no-dev

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "python", "-m", "alphalens_api"]
