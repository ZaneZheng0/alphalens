"""Public document API contracts."""

from datetime import date, datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class DocumentApiModel(BaseModel):
    """Base model for immutable camel-cased document contracts."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class DocumentDetail(DocumentApiModel):
    """Manifest provenance plus actual immutable-object availability."""

    manifest_id: str
    manifest_verified_at: date
    document_id: str
    company_code: str
    company_name: str
    title: str
    document_type: str
    event_type: str | None
    published_date: date
    report_period: str | None
    event_date: date | None
    source_name: str
    source_url: AnyHttpUrl
    source_hash: str
    ingestion_status: Literal["DISCOVERED", "VALIDATED"]
    content_available: bool
    content_type: Literal["application/pdf"]
    content_length: int | None = Field(default=None, ge=1)
    ingested_at: datetime | None = None
    content_url: str
    file_name: str
