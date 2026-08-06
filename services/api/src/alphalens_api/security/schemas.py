"""Public contracts for the local M22 Guest/Admin boundary."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class SecurityApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class AdminSessionRequest(SecurityApiModel):
    password: str = Field(min_length=1, max_length=256)


class SessionDetail(SecurityApiModel):
    role: Literal["guest", "admin"]
    authenticated: bool
    expires_at: datetime | None
    csrf_token: str | None = Field(default=None, min_length=32, max_length=160)
    debug_eval_access: bool
    operations_access: bool
    session_persistence: Literal["stateless_signed_cookie"]
    production_approved: Literal[False] = False
