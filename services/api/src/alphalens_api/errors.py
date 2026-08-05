"""Shared public API error contracts."""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class ApiErrorModel(BaseModel):
    """Base model for immutable camel-cased API errors."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class ApiErrorDetail(ApiErrorModel):
    """Actionable domain error returned inside FastAPI's detail envelope."""

    code: str
    message: str
    supported_query: str | None = None
    trace_id: str | None = None


class ApiErrorResponse(ApiErrorModel):
    """FastAPI HTTP error envelope."""

    detail: ApiErrorDetail
