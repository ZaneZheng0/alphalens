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


class ParserIdentityDetail(DocumentApiModel):
    """Expected exact parser identity for one derived artifact."""

    name: str
    version: str
    config_version: str
    fingerprint: str


class DocumentParseDetail(DocumentApiModel):
    """Compact parse state without exposing the full internal DocumentIR."""

    document_id: str
    source_hash: str
    source_available: bool
    artifact_available: bool
    status: Literal["NOT_STARTED", "PARSED", "PARTIALLY_PARSED"]
    parser: ParserIdentityDetail
    coordinate_system: Literal["normalized_top_left"]
    document_ir_hash: str | None = None
    page_count: int | None = Field(default=None, ge=1)
    text_block_count: int | None = Field(default=None, ge=0)
    image_block_count: int | None = Field(default=None, ge=0)
    low_text_page_count: int | None = Field(default=None, ge=0)
    failed_page_count: int | None = Field(default=None, ge=0)
    invalid_bbox_count: int | None = Field(default=None, ge=0)
    parse_quality: float | None = Field(default=None, ge=0, le=1)
    semantic_accuracy_evaluated: Literal[False] = False
