"""Package metadata shared by bootstrap services."""

from pydantic import BaseModel, ConfigDict


class PackageMetadata(BaseModel):
    """A small typed contract used to verify workspace package wiring."""

    model_config = ConfigDict(frozen=True)

    name: str
    version: str
