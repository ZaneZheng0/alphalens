"""Public bootstrap schemas."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    """Health response shared by liveness and readiness endpoints."""

    model_config = ConfigDict(frozen=True)

    status: Literal["ok", "not_ready"]
    service: Literal["api"]
    environment: str
